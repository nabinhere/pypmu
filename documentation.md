# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project Overview

pyPMU is a Python 3 implementation of the **IEEE C37.118.2-2011** standard for Synchrophasor Data Transfer in Power Systems. It provides tools for simulating PMUs (Phasor Measurement Units) and PDCs (Phasor Data Concentrators) used in real-time power grid monitoring.

**Note:** This project only supports IEEE C37.118.2-2011, not the earlier 2005 standard.

## Common Commands

### Installation
```bash
python3 setup.py install
# or
pip3 install synchrophasor
```

### Running Tests
```bash
python3 tests/validate_frames.py
```
Tests pass if no `AssertionError` is raised. The test validates frame encoding by comparing generated binary output against known IEEE standard hex strings.

### Running Examples
```bash
# Start a PMU simulator
python3 examples/tinyPMU.py

# Connect a PDC client (in another terminal)
python3 examples/tinyPDC.py
```

## Architecture

### Core Module: `synchrophasor/`

**frame.py** - IEEE C37.118.2 frame implementation (the foundation)
- `CommonFrame` - Abstract base class with shared frame attributes (frame_type, version, pmu_id_code, soc, frasec)
- `DataFrame` - Carries phasor measurements (voltage, current, frequency)
- `ConfigFrame1`, `ConfigFrame2` - Define measurement metadata and PMU configuration
- `CommandFrame` - Control commands (start, stop, request config/header)
- `HeaderFrame` - Descriptive text information
- All frames implement `convert2bytes()` for transmission and `convert2frame()` for parsing
- CRC-16 XModem validation on all frames

**pmu.py** - PMU server/simulator
- `Pmu` class listens on TCP port for PDC connections
- Multi-client support via threading/multiprocessing
- Key methods: `run()`, `send()`, `send_data()`, `set_configuration()`, `set_header()`
- Includes IEEE sample data (`ieee_cfg2_sample`, `ieee_data_sample`) for testing

**pdc.py** - PDC client
- `Pdc` class connects to a single PMU
- Key methods: `run()`, `start()`, `stop()`, `get()`, `get_config()`, `get_header()`

**splitter.py** - Stream relay
- `StreamSplitter` combines a PDC (upstream) and PMU (downstream) to relay data from one PMU to multiple PDCs

**utils.py** - Utilities
- `crc16xmodem()` - Frame checksum calculation
- `list2bytes()` - Byte conversion helpers

### Module Dependency Map
```
utils.py          (no internal deps)
  ↑
frame.py          → utils
  ↑
pmu.py            → frame
pdc.py            → frame
  ↑
splitter.py       → frame, pdc, pmu
```

### Data Flow Pattern
```
PMU (server) --[TCP]--> PDC (client)
     └── broadcasts to multiple connected PDCs

StreamSplitter: PMU(source) --> [PDC|PMU] --> multiple PDCs
```

### Frame Binary Format
All frames follow: `SYNC (2 bytes) | FRAMESIZE | DATA... | CRC16`
- SYNC = 0xAA + frame_type (4 bits) + version (4 bits)
- CRC calculated over entire frame except CRC field itself

## Known Limitations

- TCP only (UDP not implemented)
- Configuration Frame 3 (CFG3) not implemented
- No built-in PDC data aggregation
- Project is in alpha status and not actively maintained (last commit 2020)

--------------------------------

## Report: Changes Made to pyPMU Package

### Overview
The following modifications were made to the pyPMU package (`synchrophasor` module) to make the single PMU simulator work with the PMU Connection Tester on Windows with Python 3.10+.

---

### 1. File: `synchrophasor/frame.py`

#### Issue 1.1: Python 3.10+ Compatibility
**Problem:** `collections.Sequence` was removed in Python 3.10. It's now in `collections.abc.Sequence`.

**Error message:**
```
Error while creating Command frame: module 'collections' has no attribute 'Sequence'
```

**Changes:**
- **Line 17:** Added import for `collections.abc`
  ```python
  # Before:
  import collections

  # After:
  import collections
  import collections.abc  # For Python 3.10+ compatibility
  ```

- **Line 236:** Changed `collections.Sequence` to `collections.abc.Sequence`
  ```python
  # Before:
  if isinstance(frasec, collections.Sequence):

  # After:
  if isinstance(frasec, collections.abc.Sequence):
  ```

#### Issue 1.2: Debug Output (Optional)
**Purpose:** Added debug output to trace command parsing issues.

**Change (Line ~2600):** Added print statement to show raw command value
```python
command_int = int.from_bytes(byte_data[14:16], byteorder="big", signed=False)
print(f"[DEBUG] Raw command_int value: {command_int} (hex: 0x{command_int:04x})")
```

---

### 2. File: `synchrophasor/pmu.py`

#### Issue 2.1: Windows Multiprocessing Pickling Problem
**Problem:** On Windows, `multiprocessing.Process` uses "spawn" mode which pickles objects to send them to subprocesses. The `ConfigFrame` objects were not being pickled/unpickled correctly, causing errors when the subprocess tried to use them.

**Error observed:** The channel names error appeared when PDC connected, even though the config was created correctly.

**Changes:**
- **Line 6:** Changed Queue import from multiprocessing to threading-safe queue
  ```python
  # Before:
  from multiprocessing import Queue
  from multiprocessing import Process

  # After:
  from queue import Queue  # Changed from multiprocessing.Queue to avoid Windows pickling issues
  ```

- **Lines 222-230:** Changed from `Process` to `Thread`
  ```python
  # Before:
  process = Process(target=self.pdc_handler, args=(...))
  process.daemon = True
  process.start()
  self.clients.append(process)
  conn.close()

  # After:
  thread = Thread(target=self.pdc_handler, args=(...))
  thread.daemon = True
  thread.start()
  self.clients.append(thread)
  # Note: Don't close conn here - thread shares same memory space
  ```

#### Issue 2.2: CFG-3 Not Implemented
**Problem:** PMU Connection Tester requests CFG-3 (Configuration Frame version 3) first, but pyPMU doesn't implement CFG-3 (`cfg3 = None`). This caused an `AttributeError` when trying to call `cfg3.set_time()`.

**Error message:**
```
'NoneType' object has no attribute 'set_time'
```

**Change (Lines 345-358):** Added fallback to CFG-2 when CFG-3 is requested but not available
```python
# Before:
elif command == "cfg3":
    if set_timestamp: cfg3.set_time()
    connection.sendall(cfg3.convert2bytes())
    logger.info("[%d] - Requested Configuration frame 3 sent -> (%s:%d)",
                pmu_id, address[0], address[1])

# After:
elif command == "cfg3":
    # CFG-3 not implemented in pyPMU, send CFG-2 instead
    if cfg3 is not None:
        if set_timestamp: cfg3.set_time()
        connection.sendall(cfg3.convert2bytes())
        logger.info("[%d] - Requested Configuration frame 3 sent -> (%s:%d)",
                    pmu_id, address[0], address[1])
    else:
        print(f"[DEBUG] CFG-3 not implemented, sending CFG-2 instead")
        if set_timestamp: cfg2.set_time()
        cfg2_bytes = cfg2.convert2bytes()
        connection.sendall(cfg2_bytes)
        logger.info("[%d] - CFG-3 requested but not available, sent CFG-2 -> (%s:%d)",
                    pmu_id, address[0], address[1])
```

#### Issue 2.3: Debug Output (Optional)
**Purpose:** Added debug print statements throughout `pdc_handler` to trace connection and command handling issues.

**Additions:**
- PDC handler startup info (cfg2 type and num_pmu)
- Data receive notifications
- Command parsing results
- CFG-2 conversion and sending status

---

### Summary Table

| File | Issue | Root Cause | Fix |
|------|-------|------------|-----|
| `frame.py` | Python 3.10+ incompatibility | `collections.Sequence` moved to `collections.abc` | Updated import and usage |
| `pmu.py` | Windows pickling error | `multiprocessing.Process` pickles objects incorrectly | Changed to `threading.Thread` |
| `pmu.py` | CFG-3 crash | `cfg3` is `None` (not implemented) | Added fallback to CFG-2 |

---

### Notes

1. **Debug statements:** Several `[DEBUG]` print statements were added during troubleshooting. These can be removed for production use.

2. **Threading vs Multiprocessing:** The change from `Process` to `Thread` means PDC handlers now run in threads instead of separate processes. This is fine for most use cases but means all handlers share the same memory space and GIL.

3. **CFG-3 limitation:** The pyPMU library does not implement IEEE C37.118.2 Configuration Frame version 3. The workaround sends CFG-2 instead, which works with most PDCs.

---

## IEEE C37.118.2 Data Frame Structure

The following diagram shows the complete structure of a data frame with 6 phasors, 50 analog signals, and 1 digital word:

```
┌─────────────────────────────────────────────────────────────────────────────┐
│                        IEEE C37.118.2 DATA FRAME                            │
│                      (Single PMU with 50 Analog Signals)                    │
├─────────────────────────────────────────────────────────────────────────────┤
│                                                                             │
│  ┌─────────────────────────────────────────────────────────────────────┐    │
│  │ HEADER (14 bytes)                                                   │    │
│  ├──────────┬──────────┬──────────┬──────────────┬─────────────────────┤    │
│  │  SYNC    │FRAMESIZE │  IDCODE  │     SOC      │      FRACSEC        │    │
│  │ 2 bytes  │ 2 bytes  │ 2 bytes  │   4 bytes    │      4 bytes        │    │
│  │  0xAA01  │   278    │    1     │  1709571234  │  Fraction + Flags   │    │
│  └──────────┴──────────┴──────────┴──────────────┴─────────────────────┘    │
│                                                                             │
│  ┌─────────────────────────────────────────────────────────────────────┐    │
│  │ STAT (2 bytes) - PMU Status Flags                                   │    │
│  │ [Data Valid][PMU Sync][Sorting][Trigger][Config Change][Data Error] │    │
│  └─────────────────────────────────────────────────────────────────────┘    │
│                                                                             │
│  ┌─────────────────────────────────────────────────────────────────────┐    │
│  │ PHASORS (48 bytes) - 6 Phasors x 8 bytes each (float, polar)        │    │
│  ├─────────────┬─────────────┬─────────────┬───────────────────────────┤    │
│  │     VA      │     VB      │     VC      │  Voltages (magnitude +    │    │
│  │  Mag | Ang  │  Mag | Ang  │  Mag | Ang  │  angle in radians)        │    │
│  │ 230kV|0.02  │230kV|-2.09  │230kV|+2.09  │                           │    │
│  ├─────────────┼─────────────┼─────────────┼───────────────────────────┤    │
│  │     IA      │     IB      │     IC      │  Currents (magnitude +    │    │
│  │  Mag | Ang  │  Mag | Ang  │  Mag | Ang  │  angle in radians)        │    │
│  │ 500A|-0.18  │ 500A|-2.27  │ 500A|+1.89  │                           │    │
│  └─────────────┴─────────────┴─────────────┴───────────────────────────┘    │
│                                                                             │
│  ┌─────────────────────────────────────────────────────────────────────┐    │
│  │ FREQ (4 bytes) - Frequency Deviation from Nominal                   │    │
│  │ Value: 0.05 Hz  (actual frequency = 60 + 0.05 = 60.05 Hz)           │    │
│  └─────────────────────────────────────────────────────────────────────┘    │
│                                                                             │
│  ┌─────────────────────────────────────────────────────────────────────┐    │
│  │ DFREQ (4 bytes) - Rate of Change of Frequency (ROCOF)               │    │
│  │ Value: 0.031 Hz/s                                                   │    │
│  └─────────────────────────────────────────────────────────────────────┘    │
│                                                                             │
│  ┌─────────────────────────────────────────────────────────────────────┐    │
│  │ ANALOG (200 bytes) - 50 Analog Signals x 4 bytes each (float)       │    │
│  ├───────┬───────┬───────┬───────┬───────┬───────┬───────┬─────────────┤    │
│  │  A1   │  A2   │  A3   │  A4   │  A5   │  A6   │  A7   │     ...     │    │
│  │  45   │  72   │  18   │  93   │  31   │  67   │  54   │             │    │
│  ├───────┼───────┼───────┼───────┼───────┼───────┼───────┼─────────────┤    │
│  │  A8   │  A9   │  A10  │  A11  │  A12  │  A13  │  A14  │     ...     │    │
│  │  89   │  12   │  76   │  43   │  28   │  95   │  61   │             │    │
│  ├───────┴───────┴───────┴───────┴───────┴───────┴───────┴─────────────┤    │
│  │                    ... A15 through A49 ...                          │    │
│  ├─────────────────────────────────────────────────────────────────────┤    │
│  │  A50  │  Random integer values from 0 to 100                        │    │
│  │  37   │                                                             │    │
│  └───────┴─────────────────────────────────────────────────────────────┘    │
│                                                                             │
│  ┌─────────────────────────────────────────────────────────────────────┐    │
│  │ DIGITAL (2 bytes) - 1 Digital Word x 16 bits                        │    │
│  ├────┬────┬────┬────┬────┬────┬────┬────┬────┬────┬────┬────┬────┬────┤    │
│  │D00 │D01 │D02 │D03 │D04 │D05 │D06 │D07 │D08 │D09 │D10 │D11 │D12 │... │    │
│  │ 1  │ 0  │ 0  │ 0  │ 0  │ 0  │ 0  │ 0  │ 0  │ 0  │ 0  │ 0  │ 0  │ 0  │    │
│  └────┴────┴────┴────┴────┴────┴────┴────┴────┴────┴────┴────┴────┴────┘    │
│                                                                             │
│  ┌─────────────────────────────────────────────────────────────────────┐    │
│  │ CHK (2 bytes) - CRC-16 Checksum                                     │    │
│  │ Calculated over entire frame (excluding CHK itself)                 │    │
│  └─────────────────────────────────────────────────────────────────────┘    │
│                                                                             │
├─────────────────────────────────────────────────────────────────────────────┤
│ TOTAL FRAME SIZE: 278 bytes                                                 │
│                                                                             │
│ SIZE BREAKDOWN:                                                             │
│   Header:    14 bytes                                                       │
│   STAT:       2 bytes                                                       │
│   Phasors:   48 bytes  (6 x 8)                                              │
│   FREQ:       4 bytes                                                       │
│   DFREQ:      4 bytes                                                       │
│   Analog:   200 bytes  (50 x 4)                                             │
│   Digital:    2 bytes  (1 x 2)                                              │
│   CHK:        2 bytes                                                       │
│   ─────────────────────                                                     │
│   Total:    278 bytes                                                       │
└─────────────────────────────────────────────────────────────────────────────┘
```

### Data Flow

```
┌──────────────────┐         ┌──────────────────┐         ┌──────────────┐
│                  │   TCP   │                  │  Store  │              │
│  PMU Simulator   │────────>│   openHistorian  │────────>│   Database   │
│                  │  :1410  │                  │         │              │
│  60 frames/sec   │         │  PDC Client      │         │  Time-series │
│  278 bytes/frame │         │                  │         │              │
└──────────────────┘         └──────────────────┘         └──────────────┘
                                                                 │
                                                                 v
                                                          ┌──────────────┐
                                                          │    Python    │
                                                          │    Reader    │
                                                          │              │
                                                          │ read_hist... │
                                                          └──────────────┘
```

### Frame Transmission Timeline

```
Time ──────────────────────────────────────────────────────────────────────>

│ Frame 1 │ Frame 2 │ Frame 3 │ Frame 4 │ Frame 5 │ Frame 6 │  ...
│ 278 B   │ 278 B   │ 278 B   │ 278 B   │ 278 B   │ 278 B   │
│         │         │         │         │         │         │
├─────────┼─────────┼─────────┼─────────┼─────────┼─────────┤
0ms     16.67ms   33.33ms   50ms     66.67ms   83.33ms   100ms

Data Rate: 60 frames/second = 16.67 ms between frames
Bandwidth: 278 bytes x 60 fps = 16,680 bytes/sec = 16.3 KB/s
```

---

## Single Stream PMU Simulator

### Overview

The single stream PMU simulator (`single_pmu_simulator.py`) simulates a single PMU device broadcasting IEEE C37.118.2-2011 compliant synchrophasor data over TCP.

### Signals Transmitted

| Signal Type | Count | Description |
|-------------|-------|-------------|
| Phasors | 6 | VA, VB, VC (voltage), IA, IB, IC (current) |
| Frequency | 1 | Nominal 60 Hz with small sinusoidal deviation |
| ROCOF | 1 | Rate of change of frequency (df/dt) |
| Analog | 50 | A1 through A50 (random values 0-100) |
| Digital | 1 | 16-bit digital status word |

### Configuration

Edit these parameters at the top of the file:

```python
NUM_ANALOGS = 50  # Number of analog signals (A1, A2, ..., A50)
```

Default connection settings (in `run_pmu()` and `__main__`):

| Parameter | Default | Description |
|-----------|---------|-------------|
| `port` | 1410 | TCP port to listen on |
| `ip` | 127.0.0.1 | IP address to bind to |
| `data_rate` | 60 | Frames per second |

### Running the Simulator

```bash
# Run with default settings (port 1410, localhost)
python single_pmu_simulator.py

# Or import and run with custom settings
python -c "from single_pmu_simulator import run_pmu; run_pmu(port=4712, ip='0.0.0.0')"
```

### Expected Output

```
Starting Single PMU Simulator
  Port: 1410
  IP: 127.0.0.1
  Data rate: 60 fps
  Analog signals: 50
----------------------------------------
Listening on 127.0.0.1:1410
Waiting for PDC connections...
----------------------------------------
Frames: 60 | Freq: 60.0312 Hz | ROCOF: 0.0234 Hz/s
Frames: 120 | Freq: 59.9845 Hz | ROCOF: -0.0156 Hz/s
...
```

### Connecting a PDC

Use PMU Connection Tester or any IEEE C37.118.2 compliant PDC:

1. Set connection type: TCP
2. Host: `127.0.0.1` (or the IP where simulator runs)
3. Port: `1410` (or your configured port)
4. Click Connect

### Stopping the Simulator

Press `Ctrl+C` to gracefully shut down.

---

## Multistream PMU Simulator

### Overview

The multistream PMU simulator (`pmu_multistream_simulator.py`) simulates **50 PMUs** broadcasting on a **single TCP port**. All PMU data is combined into a single IEEE C37.118.2-2011 data frame (multistreaming mode).

### Signals Transmitted (per PMU)

| Signal Type | Count | Description |
|-------------|-------|-------------|
| Phasors | 6 | VA, VB, VC (voltage), IA, IB, IC (current) |
| Frequency | 1 | Nominal 60 Hz with sinusoidal deviation |
| ROCOF | 1 | Rate of change of frequency |
| Analog | 0 | No analog signals |
| Digital | 1 | 16-bit digital status word |

Each PMU has a unique station name (`pyPMU_001` through `pyPMU_050`) and ID code (1 through 50).

### Configuration

Edit these parameters at the top of the file:

```python
NUM_PMUS = 50     # Number of simulated PMUs
DATA_RATE = 60    # Frames per second
```

Default connection settings (in `run_multistream_pmu()` and `__main__`):

| Parameter | Default | Description |
|-----------|---------|-------------|
| `port` | 4713 | TCP port to listen on |
| `ip` | 127.0.0.1 | IP address to bind to |

### Running the Simulator

```bash
# Run with default settings (port 4713, localhost)
python pmu_multistream_simulator.py

# Or import and run with custom settings
python -c "from pmu_multistream_simulator import run_multistream_pmu; run_multistream_pmu(port=4712, ip='0.0.0.0')"
```

### Expected Output

```
==================================================
Multistream PMU Simulator
==================================================
  PMUs: 50
  Data rate: 60 fps
  Port: 4713
  IP: 127.0.0.1
--------------------------------------------------
Creating multistream configuration...
  ConfigFrame2 created: num_pmu=50, multistreaming=True
Listening on 127.0.0.1:4713
Waiting for PDC connections...
--------------------------------------------------
Frames: 60 | Time: 1.0s | FPS: 60.0 | Clients: 1
Frames: 120 | Time: 2.0s | FPS: 60.0 | Clients: 1
...
```

### Connecting a PDC

Use PMU Connection Tester or any IEEE C37.118.2 compliant PDC:

1. Set connection type: TCP
2. Host: `127.0.0.1` (or the IP where simulator runs)
3. Port: `4713` (or your configured port)
4. Click Connect

The PDC will receive data from all 50 PMUs in each frame.

### Stopping the Simulator

Press `Ctrl+C` to gracefully shut down.

### Data Diversity

Each PMU generates slightly different measurements using a phase shift based on its index:

```python
phase_shift = pmu_index * 0.05
```

This creates realistic diversity across the 50 PMUs while maintaining correlated behavior.

### Frame Size

Each multistream frame contains:

| Component | Size |
|-----------|------|
| Header (SYNC, SIZE, ID, SOC, FRACSEC) | 14 bytes |
| Per PMU: STAT + 6 phasors + FREQ + DFREQ + DIGITAL | 60 bytes × 50 |
| CRC | 2 bytes |
| **Total** | **~3,016 bytes/frame** |

At 60 fps: ~181 KB/s bandwidth usage.
