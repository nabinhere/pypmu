import time
import math
from synchrophasor.frame import ConfigFrame2
from synchrophasor.pmu import Pmu


NUM_PMUS = 50
DATA_RATE = 60  # frames per second


def create_multistream_config(num_pmus=50):
    """
    Create ConfigFrame2 for multistreaming with 50 PMUs.
    Each PMU has:
    - 6 phasors: VA, VB, VC, IA, IB, IC
    - Frequency and ROCOF (built into data frame)
    - 1 digital status word
    """

    # Conversion factors
    ph_v_conversion = int(300000.0 / 32768 * 100000)  # 915527
    ph_i_conversion = int(15000.0 / 32768 * 100000)   # 45776

    # Build lists for all 50 PMUs
    station_names = [f"PMU_{i+1:03d}" for i in range(num_pmus)]
    id_codes = list(range(1, num_pmus + 1))  # [1, 2, 3, ..., 50]

    # Same data format for all PMUs: (polar, float_phasor, float_analog, float_freq)
    data_formats = [(True, True, True, True)] * num_pmus

    # Same structure for all PMUs
    phasor_nums = [6] * num_pmus    # 6 phasors each
    analog_nums = [0] * num_pmus    # No extra analog (freq/dfreq are in frame)
    digital_nums = [1] * num_pmus   # 1 digital word each

    # Channel names for each PMU (nested list)
    channel_names = []
    for i in range(num_pmus):
        channel_names.append([
            "VA", "VB", "VC",    # Voltage phasors
            "IA", "IB", "IC",    # Current phasors
            "BREAKER"            # Digital status
        ])

    # Phasor units for each PMU (nested list)
    ph_units = []
    for i in range(num_pmus):
        ph_units.append([
            (ph_v_conversion, "v"),  # VA
            (ph_v_conversion, "v"),  # VB
            (ph_v_conversion, "v"),  # VC
            (ph_i_conversion, "i"),  # IA
            (ph_i_conversion, "i"),  # IB
            (ph_i_conversion, "i"),  # IC
        ])

    # Analog units (empty for each PMU since we use 0 analogs)
    an_units = [[] for _ in range(num_pmus)]

    # Digital units for each PMU
    dig_units = [[(0x0000, 0xFFFF)] for _ in range(num_pmus)]

    # F_NOM: 60 Hz for all
    f_noms = [60] * num_pmus

    # CFG_CNT: configuration count for all
    cfg_counts = [1] * num_pmus

    cfg = ConfigFrame2(
        pmu_id_code=1,              # Main stream ID
        time_base=1000000,          # 1 MHz time base
        num_pmu=num_pmus,           # 50 PMUs in single stream!
        station_name=station_names,
        id_code=id_codes,
        data_format=data_formats,
        phasor_num=phasor_nums,
        analog_num=analog_nums,
        digital_num=digital_nums,
        channel_names=channel_names,
        ph_units=ph_units,
        an_units=an_units,
        dig_units=dig_units,
        f_nom=f_noms,
        cfg_count=cfg_counts,
        data_rate=DATA_RATE
    )

    return cfg


def generate_measurements(t, pmu_index):
    """
    Generate simulated measurements for a single PMU.

    Returns:
        phasors: [(mag, angle_rad), ...] for VA, VB, VC, IA, IB, IC
        freq: frequency deviation in Hz (for float format)
        dfreq: ROCOF in Hz/s
    """

    # Add variation based on PMU index for realistic diversity
    phase_shift = pmu_index * 0.05  # Different phase for each PMU

    # Base voltage magnitude (~230kV with small variations)
    v_mag = 230000.0 + 2000.0 * math.sin(2 * math.pi * 0.1 * t + phase_shift)

    # Base current magnitude (~500A with variations)
    i_mag = 500.0 + 50.0 * math.sin(2 * math.pi * 0.05 * t + phase_shift)

    # Phase angles (120 degrees apart for balanced 3-phase)
    base_angle = 0.02 * math.sin(2 * math.pi * 0.2 * t + phase_shift)

    # Voltage phasors (magnitude, angle in radians)
    va_angle = base_angle
    vb_angle = base_angle - (2 * math.pi / 3)   # -120 degrees
    vc_angle = base_angle + (2 * math.pi / 3)   # +120 degrees

    # Current phasors (lagging voltage by power factor angle)
    pf_angle = 0.2 + 0.05 * math.sin(2 * math.pi * 0.1 * t)  # ~11 degrees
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

    # Frequency: small deviation around 60 Hz (different for each PMU)
    freq = 0.05 * math.sin(2 * math.pi * 0.1 * t + phase_shift)  # Deviation in Hz

    # ROCOF: derivative of frequency
    dfreq = 0.05 * 2 * math.pi * 0.1 * math.cos(2 * math.pi * 0.1 * t + phase_shift)

    return phasors, freq, dfreq


def run_multistream_pmu(port=4712, ip="0.0.0.0"):
    """
    Run a single PMU instance with 50 PMU data streams (multistreaming).
    """

    print(f"Starting multistream PMU simulator...")
    print(f"  - {NUM_PMUS} PMUs on single port {port}")
    print(f"  - Data rate: {DATA_RATE} frames/second")
    print(f"  - Binding to: {ip}")
    print("-" * 50)

    # Create PMU instance
    pmu = Pmu(
        pmu_id=1,
        data_rate=DATA_RATE,
        port=port,
        ip=ip,
        set_timestamp=True
    )

    # Set multistream configuration
    cfg = create_multistream_config(NUM_PMUS)
    pmu.set_configuration(cfg)
    pmu.set_header(f"Multistream PMU Simulator - {NUM_PMUS} PMUs at {DATA_RATE} fps")

    # Start listening
    pmu.run()
    print(f"PMU listening on {ip}:{port}")
    print("Waiting for PDC connections...")
    print("-" * 50)

    # Data transmission loop
    start_time = time.time()
    frame_interval = 1.0 / DATA_RATE
    frame_count = 0

    # Pre-create status tuple (same for all PMUs)
    stat_tuple = ("ok", True, "timestamp", False, False, False, 0, "<10", 0)

    try:
        while True:
            loop_start = time.time()

            if pmu.clients:
                t = time.time() - start_time

                # Generate data for all 50 PMUs
                all_phasors = []
                all_freq = []
                all_dfreq = []
                all_analog = []
                all_digital = []
                all_stat = []

                for i in range(NUM_PMUS):
                    phasors, freq, dfreq = generate_measurements(t, i)
                    all_phasors.append(phasors)
                    all_freq.append(freq)
                    all_dfreq.append(dfreq)
                    all_analog.append([])       # No analog channels
                    all_digital.append([0x0001])  # Breaker status
                    all_stat.append(stat_tuple)

                # Send single frame with all 50 PMU measurements
                pmu.send_data(
                    phasors=all_phasors,
                    freq=all_freq,
                    dfreq=all_dfreq,
                    analog=all_analog,
                    digital=all_digital,
                    stat=all_stat
                )

                frame_count += 1

                # Print status every second
                if frame_count % DATA_RATE == 0:
                    elapsed = time.time() - start_time
                    actual_fps = frame_count / elapsed
                    print(f"Frames: {frame_count:,} | "
                          f"Time: {elapsed:.1f}s | "
                          f"Actual FPS: {actual_fps:.1f} | "
                          f"Clients: {len(pmu.clients)}")

            # Maintain timing
            elapsed = time.time() - loop_start
            sleep_time = frame_interval - elapsed
            if sleep_time > 0:
                time.sleep(sleep_time)

    except KeyboardInterrupt:
        print("\nShutting down...")
    finally:
        pmu.stop()
        print("PMU stopped.")


if __name__ == "__main__":
    run_multistream_pmu(port=1410, ip="127.0.0.1")
