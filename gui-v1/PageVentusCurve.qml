// Characteristic: 5 points temperature -> output, temperatures ascending
// Classic GUI (gui-v1). Data: D-Bus service com.victronenergy.switch.ventus (ventus-dbus)
import QtQuick 1.1
import com.victron.velib 1.0

MbPage {
	id: root

	property string fan: "com.victronenergy.switch.ventus"

	title: "Curve"

	model: VisibleItemModel {
		MbSpinBox {
			description: "P1 Temperature"
			item {
				bind: root.fan + "/SwitchableOutput/c1_t/Dimming"
				isSetting: false
				min: 20
				max: 90
				step: 1
				decimals: 0
				unit: "\u00b0C"
			}
		}

		MbSpinBox {
			description: "P1 Output"
			item {
				bind: root.fan + "/SwitchableOutput/c1_p/Dimming"
				isSetting: false
				min: 0
				max: 100
				step: 5
				decimals: 0
				unit: "%"
			}
		}

		MbSpinBox {
			description: "P2 Temperature"
			item {
				bind: root.fan + "/SwitchableOutput/c2_t/Dimming"
				isSetting: false
				min: 20
				max: 90
				step: 1
				decimals: 0
				unit: "\u00b0C"
			}
		}

		MbSpinBox {
			description: "P2 Output"
			item {
				bind: root.fan + "/SwitchableOutput/c2_p/Dimming"
				isSetting: false
				min: 0
				max: 100
				step: 5
				decimals: 0
				unit: "%"
			}
		}

		MbSpinBox {
			description: "P3 Temperature"
			item {
				bind: root.fan + "/SwitchableOutput/c3_t/Dimming"
				isSetting: false
				min: 20
				max: 90
				step: 1
				decimals: 0
				unit: "\u00b0C"
			}
		}

		MbSpinBox {
			description: "P3 Output"
			item {
				bind: root.fan + "/SwitchableOutput/c3_p/Dimming"
				isSetting: false
				min: 0
				max: 100
				step: 5
				decimals: 0
				unit: "%"
			}
		}

		MbSpinBox {
			description: "P4 Temperature"
			item {
				bind: root.fan + "/SwitchableOutput/c4_t/Dimming"
				isSetting: false
				min: 20
				max: 90
				step: 1
				decimals: 0
				unit: "\u00b0C"
			}
		}

		MbSpinBox {
			description: "P4 Output"
			item {
				bind: root.fan + "/SwitchableOutput/c4_p/Dimming"
				isSetting: false
				min: 0
				max: 100
				step: 5
				decimals: 0
				unit: "%"
			}
		}

		MbSpinBox {
			description: "P5 Temperature"
			item {
				bind: root.fan + "/SwitchableOutput/c5_t/Dimming"
				isSetting: false
				min: 20
				max: 90
				step: 1
				decimals: 0
				unit: "\u00b0C"
			}
		}

		MbSpinBox {
			description: "P5 Output"
			item {
				bind: root.fan + "/SwitchableOutput/c5_p/Dimming"
				isSetting: false
				min: 0
				max: 100
				step: 5
				decimals: 0
				unit: "%"
			}
		}

		MbSpinBox {
			description: "Hysteresis"
			item {
				bind: root.fan + "/SwitchableOutput/c_hyst/Dimming"
				isSetting: false
				min: 0
				max: 10
				step: 0.5
				decimals: 1
				unit: "K"
			}
		}
	}
}
