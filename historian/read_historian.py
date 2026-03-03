"""
OpenHistorian Data Reader

Reads PMU phasor, analog, and digital signals from the last 2 seconds.
"""

from openHistorian.historianConnection import historianConnection
from openHistorian.historianInstance import historianInstance
from openHistorian.historianKey import historianKey
from openHistorian.historianValue import historianValue
from openHistorian.metadataCache import metadataCache
from snapDB.timestampSeekFilter import timestampSeekFilter
from snapDB.pointIDMatchFilter import pointIDMatchFilter
from datetime import datetime, timedelta, timezone
from typing import Optional, List, Dict
import numpy as np


# Signal types to read
SIGNAL_TYPES = {
    "FREQ": "Frequency",
    "DFDT": "ROCOF",
    "VPHM": "Voltage Magnitude",
    "VPHA": "Voltage Angle",
    "IPHM": "Current Magnitude",
    "IPHA": "Current Angle",
    "ALOG": "Analog",
    "DIGI": "Digital",
    "FLAG": "Status Flag"
}

# Time range
SECONDS_BACK = 0.3


def read_historian_data(seconds_back: float = SECONDS_BACK) -> Dict:
    """
    Read all PMU data from openHistorian for the last N seconds.

    Args:
        seconds_back: Number of seconds to look back

    Returns:
        Dictionary with signal data organized by type
    """
    end_time = datetime.now(tz=timezone.utc)
    start_time = end_time - timedelta(seconds=seconds_back)

    print(f"Reading data from {start_time} to {end_time}")
    print(f"Time range: {seconds_back} seconds")
    print("-" * 60)

    historian = historianConnection("localhost")
    instance: Optional[historianInstance] = None
    results = {}

    try:
        historian.Connect()

        if not historian.IsConnected or len(historian.InstanceNames) == 0:
            print("No openHistorian instances detected!")
            return results

        # Open first instance
        instance_name = historian.InstanceNames[0]
        print(f"Connected to instance: {instance_name}")
        instance = historian.OpenInstance(instance_name)

        # Refresh metadata
        historian.RefreshMetadata()
        metadata = historian.Metadata

        # Read each signal type
        for acronym, description in SIGNAL_TYPES.items():
            records = metadata.GetMeasurementsBySignalType(
                signalType=acronym,
                instanceName=instance_name
            )

            if len(records) == 0:
                continue

            point_ids = metadataCache.ToPointIDList(records)

            # Read data
            data = read_points(instance, metadata, start_time, end_time, point_ids)

            if data:
                results[acronym] = {
                    "description": description,
                    "count": len(data),
                    "data": data
                }
                print(f"{acronym} ({description}): {len(data)} values read")

        return results

    except Exception as ex:
        print(f"Error: {ex}")
        return results
    finally:
        if instance is not None:
            instance.Dispose()
        historian.Disconnect()


def read_points(instance: historianInstance, metadata: metadataCache,
                start_time: datetime, end_time: datetime,
                point_ids: List[np.uint64]) -> List[Dict]:
    """
    Read data points for given point IDs and time range.
    """
    # Remove timezone info for the filter
    start_time = start_time.replace(tzinfo=None)
    end_time = end_time.replace(tzinfo=None)

    time_filter = timestampSeekFilter.CreateFromRange(start_time, end_time)
    point_filter = pointIDMatchFilter.CreateFromList(point_ids)

    reader = instance.Read(time_filter, point_filter)

    key = historianKey()
    value = historianValue()
    data = []

    while reader.Read(key, value):
        key_str = key.ToString(metadata)
        # Parse timestamp from key string
        parts = key_str.split(" ")
        timestamp_str = parts[-2] + " " + parts[-1]
        timestamp = datetime.strptime(timestamp_str, "%Y-%m-%d %H:%M:%S.%f")

        data.append({
            "point": " ".join(parts[:-2]),
            "timestamp": timestamp,
            "value": value.AsSingle
        })

    return data


def print_results(results: Dict):
    """
    Print the results in a readable format.
    """
    print("\n" + "=" * 60)
    print("RESULTS SUMMARY")
    print("=" * 60)

    total_points = 0

    for acronym, info in results.items():
        print(f"\n{info['description']} ({acronym}):")
        print(f"  Total values: {info['count']}")

        # Show last 5 values
        data = info["data"]
        if data:
            print("  Latest values:")
            for item in data[:-1]:
                print(f"    {item['point']}: {item['value']:.4f} @ {item['timestamp']}")

        total_points += info['count']

    print("\n" + "=" * 60)
    print(f"Total data points read: {total_points}")
    print("=" * 60)


def main():
    print("=" * 60)
    print("OpenHistorian PMU Data Reader")
    print("=" * 60)

    results = read_historian_data(seconds_back=SECONDS_BACK)
    print_results(results)


if __name__ == "__main__":
    main()
