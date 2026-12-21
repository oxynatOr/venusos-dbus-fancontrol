// PID controller for a target temperature
// Classic GUI (gui-v1). Data: D-Bus service com.victronenergy.switch.ventus (ventus-dbus)
import QtQuick 1.1
import com.victron.velib 1.0

MbPage {
	id: root

	property string fan: "com.victronenergy.switch.ventus"

	title: "PID controller"

	model: VisibleItemModel {
		MbSpinBox {
			description: "Target temperature"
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

		MbSpinBox {
			description: "Kp (%/K)"
			item {
				bind: root.fan + "/SwitchableOutput/pid_kp/Dimming"
				isSetting: false
				min: 0
				max: 50
				step: 0.5
				decimals: 1
				unit: ""
			}
		}

		MbSpinBox {
			description: "Ki (%/Ks)"
			item {
				bind: root.fan + "/SwitchableOutput/pid_ki/Dimming"
				isSetting: false
				min: 0
				max: 5
				step: 0.05
				decimals: 2
				unit: ""
			}
		}

		MbSpinBox {
			description: "Kd (%s/K)"
			item {
				bind: root.fan + "/SwitchableOutput/pid_kd/Dimming"
				isSetting: false
				min: 0
				max: 100
				step: 1
				decimals: 0
				unit: ""
			}
		}

		MbSpinBox {
			description: "Minimum"
			item {
				bind: root.fan + "/SwitchableOutput/pid_min/Dimming"
				isSetting: false
				min: 0
				max: 100
				step: 5
				decimals: 0
				unit: "%"
			}
		}

		MbSpinBox {
			description: "Maximum"
			item {
				bind: root.fan + "/SwitchableOutput/pid_max/Dimming"
				isSetting: false
				min: 0
				max: 100
				step: 5
				decimals: 0
				unit: "%"
			}
		}
	}
}
