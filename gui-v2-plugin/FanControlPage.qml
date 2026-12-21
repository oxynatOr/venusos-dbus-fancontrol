// "Fan" overview in the gui-v2 navigation bar (Venus OS v3.90 and later).
// Reads and writes the D-Bus service com.victronenergy.switch.ventus
// (ventus-dbus). deviceInstance must match [dbus] device_instance.
import QtQuick
import Victron.GuiPlugins

PluginPage {
	id: root

	readonly property int fanInstance: 150

	function modeText(m) {
		switch (m) {
		case "curve": return "Curve"
		case "pid": return "PID"
		case "fixed": return "Static"
		case "boost": return "Boost"
		case "quiet": return "Quiet hours"
		case "emergency": return "Emergency"
		case "off": return PluginWords.off
		case "fail": return "Sensor error"
		}
		return PluginWords.unknown
	}

	title: "Fan"

	PluginDataItem {
		id: fanMode
		serviceType: "switch"
		deviceInstance: root.fanInstance
		path: "/Fan/Mode"
	}

	PluginDataItem {
		id: fanOk
		serviceType: "switch"
		deviceInstance: root.fanInstance
		path: "/Fan/Ok"
	}

	PluginDataItem {
		id: boostLeft
		serviceType: "switch"
		deviceInstance: root.fanInstance
		path: "/Fan/BoostRemaining"
	}

	PluginCardListView {
		PluginCard {
			id: statusCard

			title: "Fan"
			status: !fanMode.valid ? "Service not reachable"
				: fanOk.valid && fanOk.value === 0 ? "Fault"
				: root.modeText(fanMode.value)
			iconSource: Qt.resolvedUrl("fan.svg")

			PluginQuantityLabel {
				x: statusCard.contentMargin
				dataItem.serviceType: "switch"
				dataItem.deviceInstance: root.fanInstance
				dataItem.path: "/Fan/Percent"
				unit: PluginUnit.Percentage
				decimals: 0
				fontSize: PluginPalette.font_size_large
			}

			PluginListTemperature {
				flat: true
				text: "CPU"
				dataItem.serviceType: "switch"
				dataItem.deviceInstance: root.fanInstance
				dataItem.path: "/GenericInput/temp/Value"
				decimals: 1
			}

			PluginListQuantity {
				flat: true
				text: "Speed"
				dataItem.serviceType: "switch"
				dataItem.deviceInstance: root.fanInstance
				dataItem.path: "/Fan/Rpm"
				unit: PluginUnit.RevolutionsPerMinute
				decimals: 0
			}
		}

		PluginCard {
			title: "Controls"
			iconSource: Qt.resolvedUrl("fan.svg")

			PluginListSwitch {
				flat: true
				text: "Fan"
				dataItem.serviceType: "switch"
				dataItem.deviceInstance: root.fanInstance
				dataItem.path: "/SwitchableOutput/fan/State"
				writeAccessLevel: PluginAccessLevel.User
			}

			PluginListRadioButtonGroup {
				flat: true
				text: PluginWords.mode
				dataItem.serviceType: "switch"
				dataItem.deviceInstance: root.fanInstance
				dataItem.path: "/SwitchableOutput/mode/Dimming"
				optionModel: [
					{ display: "Curve", value: 0 },
					{ display: "PID", value: 1 },
					{ display: "Static", value: 2 }
				]
				writeAccessLevel: PluginAccessLevel.User
			}

			// shows the actual value; moving it switches to Static
			PluginListSlider {
				flat: true
				text: "Output"
				dataItem.serviceType: "switch"
				dataItem.deviceInstance: root.fanInstance
				dataItem.path: "/SwitchableOutput/fan/Dimming"
				from: 0
				to: 100
				stepSize: 1
				writeAccessLevel: PluginAccessLevel.User
			}

			PluginListSwitch {
				flat: true
				text: "Boost"
				secondaryText: boostLeft.valid && boostLeft.value > 0
					? Math.ceil(boostLeft.value / 60) + " min left" : ""
				dataItem.serviceType: "switch"
				dataItem.deviceInstance: root.fanInstance
				dataItem.path: "/SwitchableOutput/boost/State"
				writeAccessLevel: PluginAccessLevel.User
			}
		}

		PluginCard {
			title: PluginWords.settings
			iconSource: Qt.resolvedUrl("fan.svg")

			PluginListNavigation {
				flat: true
				text: "Curve"
				pageUrl: Qt.resolvedUrl("FanControlCurve.qml")
			}

			PluginListNavigation {
				flat: true
				text: "PID controller"
				pageUrl: Qt.resolvedUrl("FanControlPid.qml")
			}

			PluginListNavigation {
				flat: true
				text: "Quiet hours, boost, protection"
				pageUrl: Qt.resolvedUrl("FanControlTimes.qml")
			}
		}
	}
}
