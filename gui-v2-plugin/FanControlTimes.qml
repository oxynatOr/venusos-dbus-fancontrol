// Subpage: quiet hours, boost, emergency, display in the Switches pane
import QtQuick
import Victron.GuiPlugins

PluginPage {
	id: root

	readonly property int fanInstance: 150

	title: "Quiet hours, boost, protection"

	PluginItemListView {
		PluginSettingsListHeader {
			text: "Quiet hours"
		}

		PluginListSwitch {
			text: PluginWords.enabled
			dataItem.serviceType: "switch"
			dataItem.deviceInstance: root.fanInstance
			dataItem.path: "/SwitchableOutput/quiet_on/State"
			writeAccessLevel: PluginAccessLevel.User
		}

		PluginListSpinBox {
			text: "Start"
			dataItem.serviceType: "switch"
			dataItem.deviceInstance: root.fanInstance
			dataItem.path: "/SwitchableOutput/quiet_start/Dimming"
			from: 0
			to: 23
			stepSize: 1
			decimals: 0
			suffix: " h"
			writeAccessLevel: PluginAccessLevel.User
		}

		PluginListSpinBox {
			text: "End"
			caption: "May span midnight, e.g. 22 to 7"
			dataItem.serviceType: "switch"
			dataItem.deviceInstance: root.fanInstance
			dataItem.path: "/SwitchableOutput/quiet_end/Dimming"
			from: 0
			to: 23
			stepSize: 1
			decimals: 0
			suffix: " h"
			writeAccessLevel: PluginAccessLevel.User
		}

		PluginListSpinBox {
			text: "Maximum"
			caption: "Applies to Curve and PID, not to Static and Boost"
			dataItem.serviceType: "switch"
			dataItem.deviceInstance: root.fanInstance
			dataItem.path: "/SwitchableOutput/quiet_max/Dimming"
			from: 0
			to: 100
			stepSize: 1
			decimals: 0
			suffix: " %"
			writeAccessLevel: PluginAccessLevel.User
		}

		PluginSettingsListHeader {
			text: "Boost"
		}

		PluginListSpinBox {
			text: "Duration"
			caption: "How long the fan runs at 100 % after Boost is switched on"
			dataItem.serviceType: "switch"
			dataItem.deviceInstance: root.fanInstance
			dataItem.path: "/SwitchableOutput/boost_min/Dimming"
			from: 1
			to: 120
			stepSize: 1
			decimals: 0
			suffix: " min"
			writeAccessLevel: PluginAccessLevel.User
		}

		PluginSettingsListHeader {
			text: "Protection"
		}

		PluginListSpinBox {
			text: "Emergency at"
			caption: "Above this always 100 %, even with Static, Quiet hours or Off"
			dataItem.serviceType: "switch"
			dataItem.deviceInstance: root.fanInstance
			dataItem.path: "/SwitchableOutput/emergency/Dimming"
			from: 50
			to: 90
			stepSize: 1
			decimals: 0
			suffix: " °C"
			writeAccessLevel: PluginAccessLevel.User
		}

		PluginSettingsListHeader {
			text: "Display"
		}

		PluginListSwitch {
			text: "Settings in the Switches pane"
			caption: "Also shows Curve, PID and Times as cards under Switches"
			dataItem.serviceType: "switch"
			dataItem.deviceInstance: root.fanInstance
			dataItem.path: "/SwitchableOutput/c_hyst/Settings/ShowUIControl"
			writeAccessLevel: PluginAccessLevel.User
		}
	}
}
