// Settings (subpage of the overview)
// Classic GUI (gui-v1). Data: D-Bus service com.victronenergy.switch.ventus (ventus-dbus)
import QtQuick 1.1
import com.victron.velib 1.0

MbPage {
	id: root

	property string fan: "com.victronenergy.switch.ventus"

	title: "Fan settings"

	model: VisibleItemModel {
		MbSubMenu {
			description: "Curve"
			subpage: Component { PageVentusCurve {} }
		}

		MbSubMenu {
			description: "PID controller"
			subpage: Component { PageVentusPid {} }
		}

		MbSubMenu {
			description: "Quiet hours, boost, protection"
			subpage: Component { PageVentusTimes {} }
		}

		MbSwitch {
			name: "Settings under Switches (GUI v2)"
			bind: root.fan + "/SwitchableOutput/settings/State"
		}
	}
}
