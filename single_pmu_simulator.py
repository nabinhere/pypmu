"""
Single PMU Simulator - 60 frames per second
IEEE C37.118.2-2011 compliant

Signals:
- Frequency (FREQ)
- Rate of Change of Frequency (ROCOF / df/dt)
- Phase A Voltage (magnitude + angle)
- Phase B Voltage (magnitude + angle)
- Phase C Voltage (magnitude + angle)
- Phase A Current (magnitude + angle)
- Phase B Current (magnitude + angle)
- Phase C Current (magnitude + angle)
- 50 Analog signals (A1-A50)
"""
import time
import math
import random
from synchrophasor.frame import ConfigFrame2
from synchrophasor.pmu import Pmu

NUM_ANALOGS = 50


def create_config():
    """
    Create ConfigFrame2 for a single PMU with 6 phasors and 50 analog signals.
    """

    # Conversion factors for voltage and current
    ph_v_conversion = int(300000.0 / 32768 * 100000)  # ~915527
    ph_i_conversion = int(15000.0 / 32768 * 100000)   # ~45776

    # Channel names: 6 phasors + 50 analogs + 16 digital bits
    channel_names = [
        "VA", "VB", "VC",       # Voltage phasors
        "IA", "IB", "IC",       # Current phasors
    ] + [f"A{j+1}" for j in range(NUM_ANALOGS)]  # 50 analog names: A1, A2, ..., A50
    channel_names += [f"DIG{j:02d}" for j in range(16)]  # 16 digital bit names

    # Analog units: (scale, type) for each analog channel
    an_units = [(1, "pow") for _ in range(NUM_ANALOGS)]

    cfg = ConfigFrame2(
        pmu_id_code=1,
        time_base=1000000,
        num_pmu=1,
        station_name="PMU_001",
        id_code=1,
        data_format=(True, True, True, True),  # Polar, float phasors, float analog, float freq
        phasor_num=6,
        analog_num=NUM_ANALOGS,
        digital_num=1,
        channel_names=channel_names,
        ph_units=[
            (ph_v_conversion, "v"),  # VA
            (ph_v_conversion, "v"),  # VB
            (ph_v_conversion, "v"),  # VC
            (ph_i_conversion, "i"),  # IA
            (ph_i_conversion, "i"),  # IB
            (ph_i_conversion, "i"),  # IC
        ],
        an_units=an_units,
        dig_units=[(0x0000, 0xFFFF)],
        f_nom=60,
        cfg_count=1,
        data_rate=60
    )

    return cfg


def generate_measurements(t):
    """
    Generate simulated phasor and analog measurements.

    Returns:
        phasors: [(mag, angle_rad), ...] for VA, VB, VC, IA, IB, IC
        freq: frequency deviation in Hz
        dfreq: ROCOF in Hz/s
        analog: list of 50 random integer values (0-100)
    """

    # Voltage magnitude (~230kV with small variation)
    v_mag = 230000.0 + 2000.0 * math.sin(2 * math.pi * 0.1 * t)

    # Current magnitude (~500A with variation)
    i_mag = 500.0 + 50.0 * math.sin(2 * math.pi * 0.05 * t)

    # Phase angles (120 degrees apart for balanced 3-phase)
    base_angle = 0.02 * math.sin(2 * math.pi * 0.2 * t)

    va_angle = base_angle
    vb_angle = base_angle - (2 * math.pi / 3)   # -120 degrees
    vc_angle = base_angle + (2 * math.pi / 3)   # +120 degrees

    # Current angles (lagging voltage by power factor angle ~11 degrees)
    pf_angle = 0.2
    ia_angle = va_angle - pf_angle
    ib_angle = vb_angle - pf_angle
    ic_angle = vc_angle - pf_angle

    phasors = [
        (v_mag, va_angle),   # VA
        (v_mag, vb_angle),   # VB
        (v_mag, vc_angle),   # VC
        (i_mag, ia_angle),   # IA
        (i_mag, ib_angle),   # IB
        (i_mag, ic_angle),   # IC
    ]

    # Frequency: 60 Hz with small deviation
    freq = 0.05 * math.sin(2 * math.pi * 0.1 * t)

    # ROCOF (df/dt)
    dfreq = 0.05 * 2 * math.pi * 0.1 * math.cos(2 * math.pi * 0.1 * t)

    # Generate 50 random analog values (0-100)
    analog = [random.randint(0, 100) for _ in range(NUM_ANALOGS)]

    return phasors, freq, dfreq, analog


def run_pmu(port=4712, ip="127.0.0.1"):
    """Run single PMU simulator."""

    print("Starting Single PMU Simulator")
    print(f"  Port: {port}")
    print(f"  IP: {ip}")
    print(f"  Data rate: 60 fps")
    print(f"  Analog signals: {NUM_ANALOGS}")
    print("-" * 40)

    pmu = Pmu(pmu_id=1, data_rate=60, port=port, ip=ip, set_timestamp=True)

    cfg = create_config()
    pmu.set_configuration(cfg)
    pmu.set_header(f"Single PMU Simulator - 6 phasors + {NUM_ANALOGS} analogs at 60 fps")

    pmu.run()
    print(f"Listening on {ip}:{port}")
    print("Waiting for PDC connections...")
    print("-" * 40)

    start_time = time.time()
    frame_interval = 1.0 / 60
    frame_count = 0

    stat = ("ok", True, "timestamp", False, False, False, 0, "<10", 0)

    try:
        while True:
            loop_start = time.time()

            if pmu.clients:
                t = time.time() - start_time
                phasors, freq, dfreq, analog = generate_measurements(t)

                pmu.send_data(
                    phasors=phasors,
                    freq=freq,
                    dfreq=dfreq,
                    analog=analog,
                    digital=[0x0001],
                    stat=stat
                )

                frame_count += 1

                if frame_count % 60 == 0:
                    print(f"Frames: {frame_count} | Freq: {60+freq:.4f} Hz | ROCOF: {dfreq:.4f} Hz/s")

            elapsed = time.time() - loop_start
            if elapsed < frame_interval:
                time.sleep(frame_interval - elapsed)

    except KeyboardInterrupt:
        print("\nStopping...")
    finally:
        pmu.stop()


if __name__ == "__main__":
    run_pmu(port=1410, ip="127.0.0.1")
