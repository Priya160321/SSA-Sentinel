# Lab firmware

Both projects target ESP-IDF **v5.3.3** with Espressif's `xtensa-esp-elf` **13.2.0_20240530** toolchain. That ESP-IDF release provides PCNT accumulator/watch-point support used by the ESP32-S3 firmware. See the [ESP-IDF 5.3.3 PCNT guide](https://docs.espressif.com/projects/esp-idf/en/v5.3.3/esp32s3/api-reference/peripherals/pcnt.html).

Build each project from an ESP-IDF 5.3.3 terminal. Configure board-specific pins with `idf.py menuconfig`; both firmware projects refuse to start until required GPIOs are assigned, and no GPIO assignment is treated as verified for the team's exact board revisions. The DDS reference clock defaults to the common nominal 25 MHz, which must be checked against the module and calibrated before interpreting frequency accuracy. The projects exchange newline-delimited JSON at 115200 baud. The host labels runs `lab_hardware_simulation` only after both boards identify and acknowledge their commands.

## Wiring and safety

Power the GY-9833 at 3.3 V, connect DevKit MOSI/SCK/CS to module SDATA/SCLK/FSYNC, and share ground. Verify the exact module pads and measure OUT voltage before connecting to the ESP32-S3 counter input. Choose SPI and PCNT pins from the exact board pinouts. These firmware sources do not certify that a specific assembly is electrically safe or calibrated.

## Projects

- `dds_controller/`: ESP32 DevKit V1 serial setpoint receiver and AD9833 SPI driver.
- `pulse_counter/`: ESP32-S3 PCNT gate sampler with accumulator/watch-point overflow compensation and raw JSON counts.
