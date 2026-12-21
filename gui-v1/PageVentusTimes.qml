// Quiet hours, boost duration, emergency
// Classic GUI (gui-v1). Data: D-Bus service com.victronenergy.switch.ventus (ventus-dbus)
import QtQuick 1.1
import com.victron.velib 1.0

MbPage {
	id: root

	property string fan: "com.victronenergy.switch.ventus"

	title: "Quiet hours, boost, protection"

	model: VisibleItemModel {
		MbSwitch {
			name: "Quiet hours"
			bind: root.fan + "/SwitchableOutput/quiet_on/State"
		}

		MbSpinBox {
			description: "Quiet from"
			item {
				bind: root.fan + "/SwitchableOutput/quiet_start/Dimming"
				isSetting: false
				min: 0
				max: 23
				step: 1
				decimals: 0
				unit: " h"
			}
		}

		MbSpinBox {
			description: "Quiet until"
			item {
				bind: root.fan + "/SwitchableOutput/quiet_end/Dimming"
				isSetting: false
				min: 0
				max: 23
				step: 1
				decimals: 0
				unit: " h"
			}
		}

		MbSpinBox {
			description: "Quiet max."
			item {
				bind: root.fan + "/SwitchableOutput/quiet_max/Dimming"
				isSetting: false
				min: 0
				max: 100
				step: 5
				decimals: 0
				unit: "%"
			}
		}

		MbSpinBox {
			description: "Boost duration"
			item {
				bind: root.fan + "/SwitchableOutput/boost_min/Dimming"
				isSetting: false
				min: 1
				max: 120
				step: 1
				decimals: 0
				unit: " min"
			}
		}

		MbSpinBox {
			description: "Emergency at"
			item {
				bind: root.fan + "/SwitchableOutput/emergency/Dimming"
				isSetting: false
				min: 50
				max: 90
				step: 1
				decimals: 0
				unit: "\u00b0C"
			}
		}
	}
}
