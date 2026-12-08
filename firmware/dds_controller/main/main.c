#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "driver/gpio.h"
#include "driver/spi_master.h"
#include "driver/uart.h"
#include "esp_check.h"
#include "esp_err.h"
#include "esp_timer.h"
#include "cJSON.h"

#define UART_PORT UART_NUM_0
#define UART_BAUD 115200
#define LINE_MAX 512
#define FREQ0_REG 0x4000
#define CONTROL_B28 0x2000
#define CONTROL_RESET 0x0100

static spi_device_handle_t dds_spi;
static char line[LINE_MAX];
static size_t line_len;
static int last_sequence = -1;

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

static esp_err_t write_register(uint16_t value) {
    spi_transaction_t transaction = {0};
    transaction.length = 16;
    transaction.tx_data[0] = (uint8_t)(value >> 8);
    transaction.tx_data[1] = (uint8_t)value;
    transaction.flags = SPI_TRANS_USE_TXDATA;
    return spi_device_polling_transmit(dds_spi, &transaction);
}

static esp_err_t set_frequency(double hz) {
    if (!isfinite(hz) || hz < 0.1 || hz > CONFIG_DDS_MCLK_HZ / 2.0) return ESP_ERR_INVALID_ARG;
    uint32_t tuning = (uint32_t)llround(hz * 268435456.0 / CONFIG_DDS_MCLK_HZ) & 0x0fffffffU;
    ESP_RETURN_ON_ERROR(write_register(CONTROL_B28 | CONTROL_RESET), "dds", "reset");
    ESP_RETURN_ON_ERROR(write_register(FREQ0_REG | (tuning & 0x3fffU)), "dds", "freq-lsb");
    ESP_RETURN_ON_ERROR(write_register(FREQ0_REG | ((tuning >> 14) & 0x3fffU)), "dds", "freq-msb");
    return write_register(CONTROL_B28);
}

static void reply_ready(void) {
    cJSON *out = base_message("ready");
    cJSON_AddStringToObject(out, "role", "dds");
    cJSON_AddStringToObject(out, "device_id", CONFIG_DDS_DEVICE_ID);
    cJSON_AddStringToObject(out, "firmware_version", "ssa-dds-1");
    cJSON_AddNumberToObject(out, "reference_clock_hz", CONFIG_DDS_MCLK_HZ);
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
    } else if (strcmp(cmd, "set") == 0) {
        cJSON *seq = cJSON_GetObjectItemCaseSensitive(message, "seq");
        cJSON *frequency = cJSON_GetObjectItemCaseSensitive(message, "frequency_hz");
        bool sequence_ok = cJSON_IsNumber(seq) && seq->valuedouble == (double)(int)seq->valuedouble && (int)seq->valuedouble > last_sequence;
        bool frequency_ok = cJSON_IsNumber(frequency) && isfinite(frequency->valuedouble);
        esp_err_t status = sequence_ok && frequency_ok ? set_frequency(frequency->valuedouble) : ESP_ERR_INVALID_ARG;
        cJSON *out = base_message("set_ack");
        cJSON_AddNumberToObject(out, "seq", cJSON_IsNumber(seq) ? seq->valueint : -1);
        cJSON_AddBoolToObject(out, "ok", status == ESP_OK);
        cJSON_AddNumberToObject(out, "device_time_us", esp_timer_get_time());
        if (status == ESP_OK) {
            last_sequence = seq->valueint;
            cJSON_AddNumberToObject(out, "frequency_hz", frequency->valuedouble);
        } else {
            cJSON_AddStringToObject(out, "error", "invalid_sequence_frequency_or_spi_failure");
        }
        emit_json(out);
    } else if (strcmp(cmd, "stop") == 0) {
        write_register(CONTROL_B28 | CONTROL_RESET);
        cJSON *out = base_message("stopped");
        cJSON_AddNumberToObject(out, "device_time_us", esp_timer_get_time());
        emit_json(out);
    }
    cJSON_Delete(message);
}

void app_main(void) {
    if (!GPIO_IS_VALID_OUTPUT_GPIO(CONFIG_DDS_MOSI_GPIO) ||
        !GPIO_IS_VALID_OUTPUT_GPIO(CONFIG_DDS_SCLK_GPIO) ||
        !GPIO_IS_VALID_OUTPUT_GPIO(CONFIG_DDS_CS_GPIO) ||
        CONFIG_DDS_MOSI_GPIO == CONFIG_DDS_SCLK_GPIO ||
        CONFIG_DDS_MOSI_GPIO == CONFIG_DDS_CS_GPIO || CONFIG_DDS_SCLK_GPIO == CONFIG_DDS_CS_GPIO) abort();
    uart_config_t uart = {.baud_rate = UART_BAUD, .data_bits = UART_DATA_8_BITS,
        .parity = UART_PARITY_DISABLE, .stop_bits = UART_STOP_BITS_1,
        .flow_ctrl = UART_HW_FLOWCTRL_DISABLE, .source_clk = UART_SCLK_DEFAULT};
    ESP_ERROR_CHECK(uart_driver_install(UART_PORT, 2048, 0, 0, NULL, 0));
    ESP_ERROR_CHECK(uart_param_config(UART_PORT, &uart));
    gpio_reset_pin(CONFIG_DDS_CS_GPIO);
    gpio_set_direction(CONFIG_DDS_CS_GPIO, GPIO_MODE_OUTPUT);
    gpio_set_level(CONFIG_DDS_CS_GPIO, 1);
    spi_bus_config_t bus = {.mosi_io_num = CONFIG_DDS_MOSI_GPIO, .miso_io_num = -1,
        .sclk_io_num = CONFIG_DDS_SCLK_GPIO, .quadwp_io_num = -1, .quadhd_io_num = -1,
        .max_transfer_sz = 2};
    ESP_ERROR_CHECK(spi_bus_initialize(SPI2_HOST, &bus, SPI_DMA_DISABLED));
    spi_device_interface_config_t device = {.clock_speed_hz = 1000000, .mode = 2,
        .spics_io_num = CONFIG_DDS_CS_GPIO, .queue_size = 1};
    ESP_ERROR_CHECK(spi_bus_add_device(SPI2_HOST, &device, &dds_spi));
    write_register(CONTROL_B28 | CONTROL_RESET);

    uint8_t byte;
    while (true) {
        int count = uart_read_bytes(UART_PORT, &byte, 1, pdMS_TO_TICKS(100));
        if (count <= 0) continue;
        if (byte == '\n') {
            line[line_len] = '\0';
            process_line(line);
            line_len = 0;
        } else if (byte != '\r') {
            if (line_len + 1 < sizeof(line)) line[line_len++] = (char)byte;
            else line_len = 0;
        }
    }
}
