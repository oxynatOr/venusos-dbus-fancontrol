// Fan overview, hooked into the main menu (see gui-v1.sh)
// Classic GUI (gui-v1). Data: D-Bus service com.victronenergy.switch.ventus (ventus-dbus)
import QtQuick 1.1
import com.victron.velib 1.0

MbPage {
	id: root

	property string fan: "com.victronenergy.switch.ventus"

	property VBusItem mode: VBusItem { bind: root.fan + "/Fan/Mode" }
	property VBusItem percent: VBusItem { bind: root.fan + "/Fan/Percent" }
	property VBusItem rpm: VBusItem { bind: root.fan + "/Fan/Rpm" }
	property VBusItem ok: VBusItem { bind: root.fan + "/Fan/Ok" }
	property VBusItem boostLeft: VBusItem { bind: root.fan + "/Fan/BoostRemaining" }

	function modeText(m) {
		switch (m) {
		case "curve": return "Curve"
		case "pid": return "PID"
		case "fixed": return "Static"
		case "boost": return "Boost"
		case "quiet": return "Quiet hours"
		case "emergency": return "Emergency"
		case "off": return "Off"
		case "fail": return "Sensor error"
		}
		return "Unknown"
	}

	function stateText() {
		if (!mode.valid)
			return "Service not reachable"
		if (ok.valid && ok.value === 0)
			return "Fault"
		return modeText(mode.value)
	}

	title: "Fan"
	summary: !mode.valid ? "--" : (percent.valid ? Math.round(percent.value) + " %" : "--")
		+ " | " + (rpm.valid ? Math.round(rpm.value) + " rpm" : "--")
		+ " | " + stateText()

	// 0 Curve, 1 PID, 2 Static (as /SwitchableOutput/mode/Dimming)
	property int modeIndex: modeOpt.valid ? Math.round(modeOpt.value) : -1

	// Small display (480x272): the mode and its setting come first
	model: VisibleItemModel {
		MbItemValue {
			description: "State"
			item.value: root.stateText()
		}

		MbItemOptions {
			id: modeOpt
			description: "Mode"
			bind: root.fan + "/SwitchableOutput/mode/Dimming"
			possibleValues: [
				MbOption { description: "Curve"; value: 0 },
				MbOption { description: "PID"; value: 1 },
				MbOption { description: "Static"; value: 2 }
			]
		}

		// --- Setting for the selected mode ---
		MbSubMenu {
			description: "Edit curve"
			show: root.modeIndex === 0
			subpage: Component { PageVentusCurve {} }
		}

		MbSpinBox {
			description: "Target temperature"
			show: root.modeIndex === 1
			item {
				bind: root.fan + "/SwitchableOutput/pid_target/Dimming"
				isSetting: false
				min: 30
				max: 80
				step: 1
				decimals: 0
				unit: "\u00b0C"
			}
		}

		MbSubMenu {
			description: "Edit PID controller"
			show: root.modeIndex === 1
			subpage: Component { PageVentusPid {} }
		}

		MbSpinBox {
			description: "Static value"
			show: root.modeIndex === 2
			item {
				bind: root.fan + "/SwitchableOutput/fan/Dimming"
				isSetting: false
				min: 0
				max: 100
				step: 5
				decimals: 0
				unit: "%"
			}
		}

		// --- Measurements and switches ---
		MbItemValue {
			description: "CPU temperature"
			item {
				bind: root.fan + "/GenericInput/temp/Value"
				unit: "\u00b0C"
				decimals: 1
			}
		}

		MbItemValue {
			description: "Output"
			item {
				bind: root.fan + "/Fan/Percent"
				unit: "%"
				decimals: 0
			}
		}

		MbItemValue {
			description: "Speed"
			item {
				bind: root.fan + "/Fan/Rpm"
				unit: " rpm"
				decimals: 0
			}
		}

		MbSwitch {
			name: "Fan"
			bind: root.fan + "/SwitchableOutput/fan/State"
		}

		MbSwitch {
			name: "Boost"
			bind: root.fan + "/SwitchableOutput/boost/State"
		}

		MbItemValue {
			description: "Boost ends in"
			show: root.boostLeft.valid && root.boostLeft.value > 0
			item.value: Math.ceil(root.boostLeft.value / 60) + " min"
		}

		MbSubMenu {
			description: "All settings"
			subpage: Component { PageVentusSettings {} }
		}
	}
}
