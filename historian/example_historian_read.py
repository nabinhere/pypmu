from openHistorian.historianConnection import historianConnection
from openHistorian.historianInstance import historianInstance
from openHistorian.historianKey import historianKey
from openHistorian.historianValue import historianValue
from openHistorian.metadataCache import metadataCache
from snapDB.timestampSeekFilter import timestampSeekFilter
from snapDB.pointIDMatchFilter import pointIDMatchFilter
from typing import Optional, List
from datetime import datetime, timedelta, timezone
import time
import threading
import numpy as np
import os
import pp_PMUpointIDs

os.system('cls')

SIGNALS = {"Frequency": {"Acronym": "FREQ", "PointID":"834"}, 
           "VoltageMagnitude": {"Acronym": "VPHM", "PointID":"837"},
            "VoltageAngle":{"Acronym": "VPHA", "PointID":"838"},
            "CurrentMagnitude":{"Acronym": "IPHM", "PointID":"839"},
            "CurrentAngle":{"Acronym": "IPHA", "PointID":"840"}, 
            "ROCOF":{"Acronym": "DFDT", "PointID":"835"},
            "FLAG":{"Acronym": "FLAG", "PointID":"836"}}

NOW = datetime.now(tz=timezone.utc)
endTime = NOW - timedelta(seconds=0)
startTime = endTime - timedelta(seconds=3.0)

first_pmu_id = pp_PMUpointIDs.pointIDBase[0]
last_pmu_id = pp_PMUpointIDs.pointIDBase[0] + pp_PMUpointIDs.N_PMU*pp_PMUpointIDs.N_SIGNALS - 1


def readTest():
    global endTime
    global startTime
    global NOW
    # Create historian connection (the root API object)
    historian = historianConnection("localhost")
    instance: Optional[historianInstance] = None

    try:
        # print("Connecting to openHistorian...")
        historian.Connect()

        if not historian.IsConnected or len(historian.InstanceNames) == 0:
            print("No openHistorian instances detected!")
        else:
            # Get first historian instance
            initialInstance = historian.InstanceNames[0]

            # print(f"Opening \"{initialInstance}\" database instance...")
            instance = historian.OpenInstance(initialInstance)

            # Get a reference to the openHistorian metadata cache
            historian.RefreshMetadata()
            metadata = historian.Metadata

            threads = []
            readParams = {}
            for signal in SIGNALS.values():
                # Lookup measurements that represent frequency values
                
                records = metadata.GetMeasurementsBySignalType(signalType=signal["Acronym"], instanceName=initialInstance)
                recordCount = len(records)

                # print(f"Queried {recordCount:,} metadata records associated with \"{instance.Name}\" database instance.")
                
                if recordCount > 0:
                    pointIDList = metadataCache.ToPointIDList(records)
                    pointIDList = [x for x in pointIDList if (np.uint64(first_pmu_id)<=x<=np.uint64(last_pmu_id))]

                    print(f"Starting read for {len(pointIDList):,} points from {startTime} to {endTime}...\r\n")

                    readDuration, n_Data, last_timestamp = TestRead(instance, historian.Metadata, startTime, endTime, pointIDList)
                    end_minus_last_s = (endTime - last_timestamp).total_seconds() if last_timestamp is not None else None
                    now_minus_last_s = (datetime.now(tz=timezone.utc)- last_timestamp).total_seconds() if last_timestamp is not None else None
                    readParams[signal['Acronym']] = {
                        "Read_Time": readDuration,
                        "n_Data": n_Data,
                        "EndMinusLast_s": end_minus_last_s,
                        "NowMinusLast_s": now_minus_last_s
                    }

            print("Reading latest 10 minutes of data from the historian database finished.\n Here's the summary:")
            totalReadTime = 0
            totalData = 0
            print("-------------------------------------")
            print("Signal   n_Data   Read Duration   EndMinusLast_s   NowMinusLast_s")
            print("-------------------------------------")
            for key, value in readParams.items():
                print(f"{key}     {value['n_Data']}    {value['Read_Time']*1000:.3f} milliSeconds    "
                      f"{value['EndMinusLast_s'] if value['EndMinusLast_s'] is not None else 'NA'}    "
                      f"{value['NowMinusLast_s'] if value['NowMinusLast_s'] is not None else 'NA'}")
                totalReadTime += value['Read_Time']
                totalData = totalData + value['n_Data']
            print("-------------------------------------")
            print(f"Total data read:  {totalData}     \nTotal Read Time: {totalReadTime*1000:.3f} milliSeconds")

            return readParams

    except Exception as ex:
        print(f"Failed to connect: {ex}")
        return {}
    finally:
        if instance is not None:
            instance.Dispose()

        if historian.IsConnected:
            # print("Disconnecting from openHistorian")
            pass

        historian.Disconnect()

def TestRead(instance: historianInstance, metadata: metadataCache, startTime: datetime, endTime: datetime, pointIDList: List[np.uint64]):
    startTime = startTime.replace(tzinfo=None)
    endTime  = endTime.replace(tzinfo=None)
    timeFilter = timestampSeekFilter.CreateFromRange(startTime, endTime)
    pointFilter = pointIDMatchFilter.CreateFromList(pointIDList)

    opStart = time.time()
    reader = instance.Read(timeFilter, pointFilter)
    count = 0

    key = historianKey()
    value = historianValue()

    startRead = time.perf_counter()
    last_timestamp = None
    while reader.Read(key, value):
        count += 1
        key_str = key.ToString(metadata).split(" ")
        # The last and second last components of historian key form a timestamp
        tstamp = key_str[-2] + " " + key_str[-1]
        f_str = "%Y-%m-%d %H:%M:%S.%f"
        # convert to a datetime object in UTC
        current_timestamp = datetime.strptime(tstamp, f_str).replace(tzinfo=timezone.utc)

        # Track the most recent (maximum) timestamp
        if last_timestamp is None or current_timestamp > last_timestamp:
            last_timestamp = current_timestamp
    endRead = time.perf_counter()
    readDuration = endRead - startRead

    return readDuration, count, last_timestamp

    # print(f"\r\nRead complete for {count:,} points in {(time() - opStart):.2f} seconds.\r\n")


if __name__ == "__main__":
    n_iterations = 1  # run once per second for 5 seconds

    hist_now_values: List[float] = []
    hist_total_times: List[float] = []
    hist_total_data: List[int] = []

    for _ in range(n_iterations):
        NOW = datetime.now(tz=timezone.utc)
        endTime = NOW - timedelta(seconds=0)
        startTime = endTime - timedelta(seconds=10)
        hist_params = readTest()

        for v in hist_params.values():
            if v.get("NowMinusLast_s") is not None:
                hist_now_values.append(v["NowMinusLast_s"])
        if hist_params:
            hist_total_times.append(sum(v["Read_Time"] for v in hist_params.values()))
            hist_total_data.append(sum(v["n_Data"] for v in hist_params.values())) 
        time.sleep(1)

    def stats(values: List[float]):
        if not values:
            return None
        total = sum(values)
        return (min(values), total / len(values), max(values))

    hist_now = stats(hist_now_values)
    hist_time = stats(hist_total_times)
    hist_data = stats(hist_total_data)
    total_hist_points = sum(hist_total_data) if hist_total_data else 0

    print("\nSummary over all runs")
    print(f"Total historian points across runs: {total_hist_points}")
    print("Metric                 |         Minimum          |          Average         |         Maximum         ")
    print("                       |  Historian |             |  Historian |             |  Historian |            ")
    print("----------------------+------------+-------------+------------+-------------+------------+-------------")
    def row(label, h, fmt, factor=1.0):
        if h is None:
            h_min = h_avg = h_max = "NA"
        else:
            h_scaled = (h[0] * factor, h[1] * factor, h[2] * factor)
            h_min, h_avg, h_max = f"{h_scaled[0]:{fmt}}", f"{h_scaled[1]:{fmt}}", f"{h_scaled[2]:{fmt}}"
        print(f"{label:<22}| {h_min:>10} | {'':>11} | {h_avg:>10} | {'':>11} | {h_max:>10} | {'':>11}")

    row("NowMinusLast_s (s)", hist_now, ".3f", 1.0)
    row("Total read time (ms)", hist_time, ".2f", 1000.0)
    row("Total data read", hist_data, ".0f", 1.0)
