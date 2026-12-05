#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "driver/gpio.h"
#include "driver/pulse_cnt.h"
#include "driver/uart.h"
#include "esp_err.h"
#include "esp_timer.h"
#include "cJSON.h"

#define UART_PORT UART_NUM_0
#define UART_BAUD 115200
#define LINE_MAX 512

static pcnt_unit_handle_t counter_unit;
static bool running;
static bool stop_requested;
static uint32_t gate_ms = CONFIG_COUNTER_GATE_MS;
static uint32_t sequence;
static int64_t gate_start_us;
static int64_t previous_gate_end_us;
static char run_id[80];
static char line[LINE_MAX];
static size_t line_len;

static void emit_json(cJSON *message) {
    char *encoded = cJSON_PrintUnformatted(message);
    if (encoded) {
        printf("%s\n", encoded);
        fflush(stdout);
        cJSON_free(encoded);
    }
    cJSON_Delete(message);
}

static cJSON *base_message(const char *type) {
    cJSON *out = cJSON_CreateObject();
    cJSON_AddStringToObject(out, "type", type);
    return out;
}

static void reply_ready(void) {
    cJSON *out = base_message("ready");
    cJSON_AddStringToObject(out, "role", "counter");
    cJSON_AddStringToObject(out, "device_id", CONFIG_COUNTER_DEVICE_ID);
    cJSON_AddStringToObject(out, "firmware_version", "ssa-pcnt-1");
    cJSON_AddBoolToObject(out, "accumulation_enabled", true);
    cJSON_AddNumberToObject(out, "default_gate_ms", CONFIG_COUNTER_GATE_MS);
    cJSON_AddNumberToObject(out, "device_time_us", esp_timer_get_time());
    emit_json(out);
}

static void process_line(const char *input) {
    cJSON *message = cJSON_Parse(input);
    if (!message) return;
    cJSON *command = cJSON_GetObjectItemCaseSensitive(message, "cmd");
    const char *cmd = cJSON_IsString(command) ? command->valuestring : "";
    if (strcmp(cmd, "hello") == 0) {
        reply_ready();
    } else if (strcmp(cmd, "start") == 0 && !running) {
        cJSON *id = cJSON_GetObjectItemCaseSensitive(message, "run_id");
        cJSON *gate = cJSON_GetObjectItemCaseSensitive(message, "gate_ms");
        bool valid = cJSON_IsString(id) && strlen(id->valuestring) < sizeof(run_id) &&
            cJSON_IsNumber(gate) && gate->valueint >= 10 && gate->valueint <= 10000;
        cJSON *out = base_message("started");
        cJSON_AddBoolToObject(out, "ok", valid);
        if (valid) {
            strlcpy(run_id, id->valuestring, sizeof(run_id));
            gate_ms = (uint32_t)gate->valueint;
            sequence = 0;
            stop_requested = false;
            previous_gate_end_us = 0;
            ESP_ERROR_CHECK(pcnt_unit_clear_count(counter_unit));
            gate_start_us = esp_timer_get_time();
            running = true;
        } else {
            cJSON_AddStringToObject(out, "error", "invalid_run_id_or_gate_ms");
        }
        cJSON_AddNumberToObject(out, "gate_start_us", gate_start_us);
        cJSON_AddNumberToObject(out, "device_time_us", esp_timer_get_time());
        emit_json(out);
    } else if (strcmp(cmd, "stop") == 0) {
        stop_requested = true;
        if (!running) {
            cJSON *out = base_message("stopped");
            cJSON_AddNumberToObject(out, "device_time_us", esp_timer_get_time());
            emit_json(out);
        }
    }
    cJSON_Delete(message);
}

static void read_serial(void) {
    static uint8_t input;
    int read = uart_read_bytes(UART_PORT, &input, 1, 0);
    if (read <= 0) return;
    if (input == '\n') {
        line[line_len] = '\0';
        process_line(line);
        line_len = 0;
    } else if (input != '\r') {
        if (line_len + 1 < sizeof(line)) line[line_len++] = (char)input;
        else line_len = 0;
    }
}

static void capture_gate(int64_t gate_end_us) {
    int count = 0;
    ESP_ERROR_CHECK(pcnt_unit_get_count(counter_unit, &count));
    bool accumulated = count >= CONFIG_COUNTER_HIGH_LIMIT || count <= -CONFIG_COUNTER_HIGH_LIMIT;
    int64_t gap_before_us = previous_gate_end_us ? gate_start_us - previous_gate_end_us : 0;
    cJSON *out = base_message("sample");
    cJSON_AddStringToObject(out, "device_id", CONFIG_COUNTER_DEVICE_ID);
    cJSON_AddStringToObject(out, "firmware_version", "ssa-pcnt-1");
    cJSON_AddStringToObject(out, "run_id", run_id);
    cJSON_AddNumberToObject(out, "seq", sequence++);
    cJSON_AddNumberToObject(out, "count", count);
    cJSON_AddNumberToObject(out, "gate_start_us", gate_start_us);
    cJSON_AddNumberToObject(out, "gate_end_us", gate_end_us);
    cJSON_AddNumberToObject(out, "gate_us", gate_end_us - gate_start_us);
    cJSON_AddNumberToObject(out, "gap_before_us", gap_before_us);
    cJSON_AddNumberToObject(out, "device_time_us", gate_end_us);
    cJSON_AddBoolToObject(out, "overflow", false);
    cJSON_AddBoolToObject(out, "overflow_compensated", accumulated);
    cJSON_AddBoolToObject(out, "reset", false);
    cJSON_AddBoolToObject(out, "discontinuity", gap_before_us > 0);
    cJSON *flags = cJSON_CreateArray();
    if (accumulated) cJSON_AddItemToArray(flags, cJSON_CreateString("pcnt_accumulator_used"));
    cJSON_AddItemToObject(out, "flags", flags);
    emit_json(out);
    ESP_ERROR_CHECK(pcnt_unit_clear_count(counter_unit));
    previous_gate_end_us = gate_end_us;
    gate_start_us = esp_timer_get_time();
}

void app_main(void) {
    if (!GPIO_IS_VALID_GPIO(CONFIG_COUNTER_SIGNAL_GPIO)) abort();
    uart_config_t uart = {.baud_rate = UART_BAUD, .data_bits = UART_DATA_8_BITS,
        .parity = UART_PARITY_DISABLE, .stop_bits = UART_STOP_BITS_1,
        .flow_ctrl = UART_HW_FLOWCTRL_DISABLE, .source_clk = UART_SCLK_DEFAULT};
    ESP_ERROR_CHECK(uart_driver_install(UART_PORT, 2048, 0, 0, NULL, 0));
    ESP_ERROR_CHECK(uart_param_config(UART_PORT, &uart));

    pcnt_unit_config_t unit_config = {.low_limit = -CONFIG_COUNTER_HIGH_LIMIT,
        .high_limit = CONFIG_COUNTER_HIGH_LIMIT, .flags.accum_count = true};
    ESP_ERROR_CHECK(pcnt_new_unit(&unit_config, &counter_unit));
    ESP_ERROR_CHECK(pcnt_unit_add_watch_point(counter_unit, CONFIG_COUNTER_HIGH_LIMIT));
    ESP_ERROR_CHECK(pcnt_unit_add_watch_point(counter_unit, -CONFIG_COUNTER_HIGH_LIMIT));
    pcnt_chan_config_t channel_config = {.edge_gpio_num = CONFIG_COUNTER_SIGNAL_GPIO,
        .level_gpio_num = -1};
    pcnt_channel_handle_t channel;
    ESP_ERROR_CHECK(pcnt_new_channel(counter_unit, &channel_config, &channel));
    ESP_ERROR_CHECK(pcnt_channel_set_edge_action(channel, PCNT_CHANNEL_EDGE_ACTION_INCREASE,
        PCNT_CHANNEL_EDGE_ACTION_HOLD));
    ESP_ERROR_CHECK(pcnt_channel_set_level_action(channel, PCNT_CHANNEL_LEVEL_ACTION_KEEP,
        PCNT_CHANNEL_LEVEL_ACTION_KEEP));
    if (CONFIG_COUNTER_GLITCH_NS > 0) {
        pcnt_glitch_filter_config_t filter = {.max_glitch_ns = CONFIG_COUNTER_GLITCH_NS};
        ESP_ERROR_CHECK(pcnt_unit_set_glitch_filter(counter_unit, &filter));
    }
    ESP_ERROR_CHECK(pcnt_unit_enable(counter_unit));
    ESP_ERROR_CHECK(pcnt_unit_clear_count(counter_unit));
    ESP_ERROR_CHECK(pcnt_unit_start(counter_unit));

    while (true) {
        read_serial();
        int64_t now = esp_timer_get_time();
        if (running && now - gate_start_us >= (int64_t)gate_ms * 1000) {
            capture_gate(now);
            if (stop_requested) {
                ESP_ERROR_CHECK(pcnt_unit_stop(counter_unit));
                running = false;
                cJSON *out = base_message("stopped");
                cJSON_AddNumberToObject(out, "device_time_us", now);
                emit_json(out);
            }
        }
        vTaskDelay(pdMS_TO_TICKS(1));
    }
}
