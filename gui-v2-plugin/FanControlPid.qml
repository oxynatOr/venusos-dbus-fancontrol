// Subpage: PID controller for a target temperature
import QtQuick
import Victron.GuiPlugins

PluginPage {
	id: root

	readonly property int fanInstance: 150

	title: "PID controller"

	PluginItemListView {
		PluginPrimaryListLabel {
			text: "In PID mode the fan holds the CPU at the target temperature. Kp: percent per degree of deviation. Ki: how quickly a remaining deviation is corrected. Kd: damps fast temperature changes (usually 0)."
		}

		PluginListSpinBox {
			text: "Target temperature"
			dataItem.serviceType: "switch"
			dataItem.deviceInstance: root.fanInstance
			dataItem.path: "/SwitchableOutput/pid_target/Dimming"
			from: 30
			to: 80
			stepSize: 1
			decimals: 0
			suffix: " °C"
			writeAccessLevel: PluginAccessLevel.User
		}

		PluginListSpinBox {
			text: "Kp"
			dataItem.serviceType: "switch"
			dataItem.deviceInstance: root.fanInstance
			dataItem.path: "/SwitchableOutput/pid_kp/Dimming"
			from: 0
			to: 50
			stepSize: 0.5
			decimals: 1
			suffix: " %/K"
			writeAccessLevel: PluginAccessLevel.User
		}

		PluginListSpinBox {
			text: "Ki"
			dataItem.serviceType: "switch"
			dataItem.deviceInstance: root.fanInstance
			dataItem.path: "/SwitchableOutput/pid_ki/Dimming"
			from: 0
			to: 5
			stepSize: 0.05
			decimals: 2
			suffix: " %/(K·s)"
			writeAccessLevel: PluginAccessLevel.User
		}

		PluginListSpinBox {
			text: "Kd"
			dataItem.serviceType: "switch"
			dataItem.deviceInstance: root.fanInstance
			dataItem.path: "/SwitchableOutput/pid_kd/Dimming"
			from: 0
			to: 100
			stepSize: 1
			decimals: 0
			suffix: " %·s/K"
			writeAccessLevel: PluginAccessLevel.User
		}

		PluginListSpinBox {
			text: "Minimum"
			caption: "Lower limit, even when the CPU is cool"
			dataItem.serviceType: "switch"
			dataItem.deviceInstance: root.fanInstance
			dataItem.path: "/SwitchableOutput/pid_min/Dimming"
			from: 0
			to: 100
			stepSize: 1
			decimals: 0
			suffix: " %"
			writeAccessLevel: PluginAccessLevel.User
		}

		PluginListSpinBox {
			text: "Maximum"
			dataItem.serviceType: "switch"
			dataItem.deviceInstance: root.fanInstance
			dataItem.path: "/SwitchableOutput/pid_max/Dimming"
			from: 0
			to: 100
			stepSize: 1
			decimals: 0
			suffix: " %"
			writeAccessLevel: PluginAccessLevel.User
		}
	}
}
