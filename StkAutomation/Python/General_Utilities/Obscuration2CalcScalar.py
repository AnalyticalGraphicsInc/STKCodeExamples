# Calculates obscuration data for specified sensor and objects,
# writes data to .csc file and imports as a calc scalar component.
# Creates condition component and satisfaction interval list in analysis workbench.

import os
from agi.stk13.stkdesktop import STKDesktop
from agi.stk13.stkobjects import AgDrResult, AgScenario, AgStkObjectRoot
from agi.stk13.vgt import AgCrdnCalcScalarFile, AgCrdnConditionScalarBounds, AgCrdnEventIntervalListCondition, AgECrdnConditionThresholdOption

# Attach to running STK instance and get the IAgStkObjectRoot interface and scenario object
stk = STKDesktop.AttachToApplication()
root = AgStkObjectRoot(stk.Root)
scenario = AgScenario(root.CurrentScenario)
current_dir = os.path.dirname(os.path.abspath(__file__))

# Inputs =================================
sensorPath = "*/Satellite/Satellite1/Sensor/Sensor1"
obscuringObjects = ["Satellite/Satellite1"] #add all obscuring objects
nonobscuringObjects = ["Satellite/Satellite2"] #add all other non-obscuring objects
startTime = scenario.StartTime
stopTime = scenario.StopTime
step = 1
metric = 50 #percent
saveFile = current_dir + "/obscurationScalar.csc"
# ========================================

# Set up and run sensor obscuration tool
root.ExecuteCommand("VO " + sensorPath + " Obscuration DeleteData")
root.ExecuteCommand("VO " + sensorPath + " Obscuration DontRenderNormalWindows On")
for objPath in obscuringObjects:
    root.ExecuteCommand("VO " + sensorPath + " Obscuration Object On " + objPath)
for objPath in nonobscuringObjects:
    root.ExecuteCommand("VO " + sensorPath + " Obscuration Object Off " + objPath)
root.ExecuteCommand("VO " + sensorPath + " Obscuration Compute " + '"' + startTime + '" "' + stopTime + '" ' + str(step))

# Pull times and percent obscuration
sensor = root.GetObjectFromPath(sensorPath)
obsResult = AgDrResult(sensor.DataProviders.Item("Obscuration").ExecElements(scenario.StartTime, scenario.StopTime, step, ["Time", "Percent Obscured"]))
time = obsResult.DataSets.GetDataSetByName("Time").GetValues()
pct = obsResult.DataSets.GetDataSetByName("Percent Obscured").GetValues()

# Write data provider results to calc scalar file (.csc)
with open(saveFile, "w") as f:
    header = [
        "stk.v.13.0\n",
        "BEGIN Data\n",
        "TimeFormat UTCG\n",
        "NumberOfIntervals 1\n",
        "BEGIN Interval\n",
        "NumberOfPoints " + str(len(time)) + "\n",
        "BEGIN TimeValues\n",
    ]
    f.writelines(header)
    for i in range(len(time)):
        f.write(time[i] + " " + str(pct[i]) + "\n")

# Import calc scalar file to STK
try:
    obsScalar = AgCrdnCalcScalarFile(sensor.Vgt.CalcScalars.Factory.CreateCalcScalarFile("objObscuration", "", saveFile))
except Exception:
    obsScalar = AgCrdnCalcScalarFile(sensor.Vgt.CalcScalars.Item("objObscuration"))
    obsScalar.Filename = saveFile
    obsScalar.Reload()

# Create condition for obj obscuration - if obscuration is greater than metric
try:
    obsCondition = AgCrdnConditionScalarBounds(sensor.Vgt.Conditions.Factory.CreateConditionScalarBounds("ifObscured", ""))
except Exception:
    obsCondition = AgCrdnConditionScalarBounds(sensor.Vgt.Conditions.Item("ifObscured"))
obsCondition.Scalar = obsScalar
obsCondition.Operation = (AgECrdnConditionThresholdOption.eCrdnConditionThresholdOptionAboveMin)
obsCondition.SetMinimumUnitless(metric)

# Create satisfaction interval list for when metric met
try:
    obsIntervals = AgCrdnEventIntervalListCondition(sensor.Vgt.EventIntervalLists.Factory.CreateEventIntervalListCondition("obscurationTimes", ""))
except Exception:
    obsIntervals = AgCrdnEventIntervalListCondition(sensor.Vgt.EventIntervalLists.Item("obscurationTimes"))
obsIntervals.Condition = obsCondition

# Print times when metric met
obsIntervalsResult = obsIntervals.FindIntervals().Intervals
print("Obscuration Times: " + sensorPath + "\n----------------------------------")
for i in range(obsIntervalsResult.Count):
    print(obsIntervalsResult.Item(i).Start + " to " + obsIntervalsResult.Item(i).Stop)
print("\n----------------------------------")