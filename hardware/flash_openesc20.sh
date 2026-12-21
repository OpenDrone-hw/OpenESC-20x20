#!/usr/bin/env bash
# flash_openesc20.sh: Production flash script for OpenESC-20x20
# (AT32F421G8U7). Flashes bootloader, AM32 firmware and EEPROM defaults via the
# ST-LINK V2 pogo-pin jig.
#
# Flashes the build every OpenESC ships with (both sizes run the same image):
#   firmware    AM32 2.21, OpenDrone AM32 fork
#               (github.com/OpenDrone-hw/AM32, branch feat/openesc-20-target),
#               target OPENESC_20_F421
#   bootloader  AM32 F421 PB4 V17 (same bytes as AM32_F421_BOOTLOADER_PB4_V17.hex
#               of github.com/am32-firmware/AM32-bootloader v17.0.0, gaps 0x00)
#   EEPROM      AM32 EEPROM v4 defaults, 192 B at 0x08007C00
# The shipped build and the update advice: https://opendrone.be/guides/flash
# (machine-readable: https://opendrone.be/api/firmware.json).
#
# Required environment variables:
#   AM32_UNLOCKER_DIR  Path to an AM32-unlocker checkout (provides the bundled
#                      openocd and the ST-LINK probe config)
#   AM32_IMAGE_DIR     Directory holding the three .bin files named below; each
#                      is checked against its SHA-256 before anything is flashed
set -euo pipefail

# ─── Paths ───────────────────────────────────────────────────────────────────
UNLOCKER_DIR="${AM32_UNLOCKER_DIR:?Set AM32_UNLOCKER_DIR to your AM32-unlocker checkout}"
IMAGE_DIR="${AM32_IMAGE_DIR:?Set AM32_IMAGE_DIR to the directory holding the AM32 .bin images}"

OPENOCD="${UNLOCKER_DIR}/tools/macos/openocd/bin/openocd"
OPENOCD_SCRIPTS="${UNLOCKER_DIR}/tools/macos/openocd/share/openocd/scripts"
PROBE_CFG="${UNLOCKER_DIR}/probes/stlink.cfg"

BOOTLOADER="${IMAGE_DIR}/AM32_F421_BOOTLOADER_PB4_V17.bin"
FIRMWARE="${IMAGE_DIR}/AM32_OPENESC_20_F421_2.21.bin"
EEPROM="${IMAGE_DIR}/AM32_EEPROM_DEFAULT_v4.bin"
BOOTLOADER_SHA256="e71b26d7afd4279c4b0624a4f0993876040f82046937486002815a1e5d6f35bc"
FIRMWARE_SHA256="24ed68c8d0e6eb3b9f0f0cd3713cb08397a805cf9a2450d9254d818c457c3b66"
EEPROM_SHA256="8e5cd69bc32e07154e9866ca737ee53a9d5b134059934fbfd9c3df664e2b1fa6"

# ─── Audio feedback (macOS) ──────────────────────────────────────────────────
sound_pass() {
    say -v Samantha "pass" &
    afplay /System/Library/Sounds/Glass.aiff &
}

sound_fail() {
    say -v Samantha "fail" &
    afplay /System/Library/Sounds/Sosumi.aiff &
}

# ─── Preflight checks ───────────────────────────────────────────────────────
for f in "$OPENOCD" "$PROBE_CFG" "$BOOTLOADER" "$FIRMWARE" "$EEPROM"; do
    if [[ ! -f "$f" ]]; then
        echo "ERROR: missing file: $f"
        exit 1
    fi
done

check_sha256() {
    local actual
    actual=$(shasum -a 256 "$1" | cut -d' ' -f1)
    if [[ "$actual" != "$2" ]]; then
        echo "ERROR: SHA-256 mismatch: $1"
        echo "  expected $2"
        echo "  got      $actual"
        exit 1
    fi
}
check_sha256 "$BOOTLOADER" "$BOOTLOADER_SHA256"
check_sha256 "$FIRMWARE" "$FIRMWARE_SHA256"
check_sha256 "$EEPROM" "$EEPROM_SHA256"

echo "=== OpenESC Production Flash ==="
echo "Bootloader: $(basename "$BOOTLOADER")"
echo "Firmware:   $(basename "$FIRMWARE")"
echo "EEPROM:     $(basename "$EEPROM")"
echo ""

# ─── OpenOCD TCL flash script ────────────────────────────────────────────────
# Inline TCL: unlock → erase → program bootloader → verify → program firmware → verify
#             → program EEPROM defaults → verify
TCL_SCRIPT=$(cat <<'TCLEOF'
proc at32f421_disable_write_protection {} {
    set AT32_FLASH_BANK1_REG_1 0x40022000
    set AT32_USD_ADDR_1 0x1FFFF800
    set KEY1 0x45670123
    set KEY2 0xCDEF89AB

    reset halt
    wait_halt

    # Unlock flash and USD
    at32f421xx.cpu write_memory [expr $AT32_FLASH_BANK1_REG_1+0x04] 32 $KEY1
    at32f421xx.cpu write_memory [expr $AT32_FLASH_BANK1_REG_1+0x04] 32 $KEY2
    at32f421xx.cpu write_memory [expr $AT32_FLASH_BANK1_REG_1+0x08] 32 $KEY1
    at32f421xx.cpu write_memory [expr $AT32_FLASH_BANK1_REG_1+0x08] 32 $KEY2

    # Erase USD
    at32f421xx.cpu write_memory [expr $AT32_FLASH_BANK1_REG_1+0x10] 32 0x220
    at32f421xx.cpu write_memory [expr $AT32_FLASH_BANK1_REG_1+0x10] 32 0x260
    sleep 1000

    # Re-unlock after erase
    at32f421xx.cpu write_memory [expr $AT32_FLASH_BANK1_REG_1+0x04] 32 $KEY1
    at32f421xx.cpu write_memory [expr $AT32_FLASH_BANK1_REG_1+0x04] 32 $KEY2
    at32f421xx.cpu write_memory [expr $AT32_FLASH_BANK1_REG_1+0x08] 32 $KEY1
    at32f421xx.cpu write_memory [expr $AT32_FLASH_BANK1_REG_1+0x08] 32 $KEY2

    # Program USD: FAP=0xA5 (unlocked), all EPP=0xFF (no protection)
    at32f421xx.cpu write_memory [expr $AT32_FLASH_BANK1_REG_1+0x10] 32 0x210
    at32f421xx.cpu write_memory [expr $AT32_USD_ADDR_1]    16 0xA5
    at32f421xx.cpu write_memory [expr $AT32_USD_ADDR_1+2]  16 0xFF
    at32f421xx.cpu write_memory [expr $AT32_USD_ADDR_1+4]  16 0xFF
    at32f421xx.cpu write_memory [expr $AT32_USD_ADDR_1+6]  16 0xFF
    at32f421xx.cpu write_memory [expr $AT32_USD_ADDR_1+8]  16 0xFF
    at32f421xx.cpu write_memory [expr $AT32_USD_ADDR_1+10] 16 0xFF
    at32f421xx.cpu write_memory [expr $AT32_USD_ADDR_1+12] 16 0xFF
    at32f421xx.cpu write_memory [expr $AT32_USD_ADDR_1+14] 16 0xFF
    at32f421xx.cpu write_memory [expr $AT32_FLASH_BANK1_REG_1+0x10] 32 0x80
    sleep 1000

    reset halt
}

init
reset halt

echo ">>> Unlocking flash protection..."
at32f421_disable_write_protection

echo ">>> Erasing sectors 0-4..."
init
reset halt
flash erase_sector 0 0 4

echo ">>> Programming bootloader (bin, 0x08000000)..."
flash write_image erase {__BOOTLOADER__} 0x08000000 bin

echo ">>> Verifying bootloader..."
verify_image {__BOOTLOADER__} 0x08000000 bin

echo ">>> Programming firmware (bin, 0x08001000)..."
flash write_image erase {__FIRMWARE__} 0x08001000 bin

echo ">>> Verifying firmware..."
verify_image {__FIRMWARE__} 0x08001000 bin

echo ">>> Programming EEPROM defaults (bin, 0x08007C00)..."
flash write_image erase {__EEPROM__} 0x08007C00 bin

echo ">>> Verifying EEPROM defaults..."
verify_image {__EEPROM__} 0x08007C00 bin

echo ">>> ALL DONE"
exit
TCLEOF
)

# Substitute actual file paths into TCL script
TCL_SCRIPT="${TCL_SCRIPT//__BOOTLOADER__/$BOOTLOADER}"
TCL_SCRIPT="${TCL_SCRIPT//__FIRMWARE__/$FIRMWARE}"
TCL_SCRIPT="${TCL_SCRIPT//__EEPROM__/$EEPROM}"

# ─── Flash one board ─────────────────────────────────────────────────────────
flash_one() {
    local tmpfile
    tmpfile=$(mktemp /tmp/flash_openesc20.XXXXXX.cfg)
    # Compose full OpenOCD config: probe + target + TCL script
    {
        cat "$PROBE_CFG"
        echo 'source [find target/at32f421xx.cfg]'
        echo "$TCL_SCRIPT"
    } > "$tmpfile"

    echo "--- Flashing board ---"
    local start_time
    start_time=$(date +%s)

    if "$OPENOCD" -s "$OPENOCD_SCRIPTS" -f "$tmpfile" 2>&1; then
        local elapsed=$(( $(date +%s) - start_time ))
        echo ""
        echo "=== PASS (${elapsed}s) ==="
        sound_pass
        rm -f "$tmpfile"
        return 0
    else
        local elapsed=$(( $(date +%s) - start_time ))
        echo ""
        echo "=== FAIL (${elapsed}s) ==="
        sound_fail
        rm -f "$tmpfile"
        return 1
    fi
}

# ─── Wait for ST-LINK disconnect/reconnect ───────────────────────────────────
wait_for_stlink_disconnect() {
    echo "Waiting for board removal (ST-LINK disconnect)..."
    while system_profiler SPUSBDataType 2>/dev/null | grep -qi "ST-LINK"; do
        sleep 0.3
    done
    echo "Board removed."
}

wait_for_stlink_connect() {
    echo "Waiting for next board (ST-LINK connect)..."
    while ! system_profiler SPUSBDataType 2>/dev/null | grep -qi "ST-LINK"; do
        sleep 0.3
    done
    # Brief settle time for USB enumeration
    sleep 0.5
    echo "ST-LINK detected."
}

# ─── Main ────────────────────────────────────────────────────────────────────
LOOP_MODE=false
if [[ "${1:-}" == "--loop" ]]; then
    LOOP_MODE=true
    echo "Loop mode enabled: swap boards on jig, auto-flashes next."
    echo ""
fi

PASS_COUNT=0
FAIL_COUNT=0

while true; do
    flash_one && PASS_COUNT=$((PASS_COUNT + 1)) || FAIL_COUNT=$((FAIL_COUNT + 1))

    if [[ "$LOOP_MODE" == false ]]; then
        break
    fi

    echo ""
    echo "Score: ${PASS_COUNT} pass / ${FAIL_COUNT} fail"
    echo ""
    wait_for_stlink_disconnect
    wait_for_stlink_connect
done

if [[ "$LOOP_MODE" == true ]]; then
    echo ""
    echo "Final score: ${PASS_COUNT} pass / ${FAIL_COUNT} fail"
fi
