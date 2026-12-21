// Subpage: characteristic temperature -> output (5 points)
import QtQuick
import Victron.GuiPlugins

PluginPage {
	id: root

	readonly property int fanInstance: 150
	readonly property var points: [
		[t1.value, p1.value], [t2.value, p2.value], [t3.value, p3.value],
		[t4.value, p4.value], [t5.value, p5.value]
	]

	title: "Curve"

	PluginDataItem {
		id: cpuTemp
		serviceType: "switch"
		deviceInstance: root.fanInstance
		path: "/GenericInput/temp/Value"
	}

	PluginItemListView {
		// Preview: x = temperature 20..90 C, y = output 0..100 %
		PluginListSetting {
			Canvas {
				id: plot

				property var pts: root.points
				property real now: cpuTemp.valid ? cpuTemp.value : -1

				width: parent ? parent.width : 300
				height: 150
				onPtsChanged: requestPaint()
				onNowChanged: requestPaint()
				onWidthChanged: requestPaint()

				onPaint: {
					var ctx = getContext("2d")
					var m = 8
					var w = width - 2 * m
					var h = height - 2 * m
					function x(t) { return m + w * (Math.min(90, Math.max(20, t)) - 20) / 70 }
					function y(p) { return m + h * (1 - Math.min(100, Math.max(0, p)) / 100) }
					ctx.reset()
					ctx.lineWidth = 1
					ctx.strokeStyle = PluginPalette.color_font_disabled
					for (var g = 0; g <= 100; g += 25) {
						ctx.beginPath(); ctx.moveTo(m, y(g)); ctx.lineTo(m + w, y(g)); ctx.stroke()
					}
					var ok = true
					for (var i = 0; i < pts.length; i++) {
						if (typeof pts[i][0] !== "number" || typeof pts[i][1] !== "number")
							ok = false
					}
					if (!ok)
						return
					ctx.lineWidth = 3
					ctx.strokeStyle = PluginPalette.color_brand
					ctx.beginPath()
					ctx.moveTo(x(20), y(pts[0][1]))
					for (i = 0; i < pts.length; i++)
						ctx.lineTo(x(pts[i][0]), y(pts[i][1]))
					ctx.lineTo(x(90), y(pts[pts.length - 1][1]))
					ctx.stroke()
					ctx.fillStyle = PluginPalette.color_brand
					for (i = 0; i < pts.length; i++) {
						ctx.beginPath(); ctx.arc(x(pts[i][0]), y(pts[i][1]), 5, 0, 2 * Math.PI); ctx.fill()
					}
					if (now >= 20) {
						ctx.lineWidth = 2
						ctx.strokeStyle = PluginPalette.color_warning
						ctx.beginPath(); ctx.moveTo(x(now), m); ctx.lineTo(x(now), m + h); ctx.stroke()
					}
				}
			}
		}

		PluginPrimaryListLabel {
			text: "Between the points the output is interpolated linearly; below P1 the value of P1 applies, above P5 the value of P5. The temperatures must ascend from P1 to P5, otherwise the change is rejected. Orange line: current CPU temperature."
		}

		PluginSettingsListHeader {
			text: "Point 1"
		}

		PluginListSpinBox {
			id: t1
			text: "Temperature"
			dataItem.serviceType: "switch"
			dataItem.deviceInstance: root.fanInstance
			dataItem.path: "/SwitchableOutput/c1_t/Dimming"
			from: 20
			to: 90
			stepSize: 1
			suffix: " °C"
			writeAccessLevel: PluginAccessLevel.User
		}

		PluginListSpinBox {
			id: p1
			text: "Output"
			dataItem.serviceType: "switch"
			dataItem.deviceInstance: root.fanInstance
			dataItem.path: "/SwitchableOutput/c1_p/Dimming"
			from: 0
			to: 100
			stepSize: 1
			suffix: " %"
			writeAccessLevel: PluginAccessLevel.User
		}

		PluginSettingsListHeader {
			text: "Point 2"
		}

		PluginListSpinBox {
			id: t2
			text: "Temperature"
			dataItem.serviceType: "switch"
			dataItem.deviceInstance: root.fanInstance
			dataItem.path: "/SwitchableOutput/c2_t/Dimming"
			from: 20
			to: 90
			stepSize: 1
			suffix: " °C"
			writeAccessLevel: PluginAccessLevel.User
		}

		PluginListSpinBox {
			id: p2
			text: "Output"
			dataItem.serviceType: "switch"
			dataItem.deviceInstance: root.fanInstance
			dataItem.path: "/SwitchableOutput/c2_p/Dimming"
			from: 0
			to: 100
			stepSize: 1
			suffix: " %"
			writeAccessLevel: PluginAccessLevel.User
		}

		PluginSettingsListHeader {
			text: "Point 3"
		}

		PluginListSpinBox {
			id: t3
			text: "Temperature"
			dataItem.serviceType: "switch"
			dataItem.deviceInstance: root.fanInstance
			dataItem.path: "/SwitchableOutput/c3_t/Dimming"
			from: 20
			to: 90
			stepSize: 1
			suffix: " °C"
			writeAccessLevel: PluginAccessLevel.User
		}

		PluginListSpinBox {
			id: p3
			text: "Output"
			dataItem.serviceType: "switch"
			dataItem.deviceInstance: root.fanInstance
			dataItem.path: "/SwitchableOutput/c3_p/Dimming"
			from: 0
			to: 100
			stepSize: 1
			suffix: " %"
			writeAccessLevel: PluginAccessLevel.User
		}

		PluginSettingsListHeader {
			text: "Point 4"
		}

		PluginListSpinBox {
			id: t4
			text: "Temperature"
			dataItem.serviceType: "switch"
			dataItem.deviceInstance: root.fanInstance
			dataItem.path: "/SwitchableOutput/c4_t/Dimming"
			from: 20
			to: 90
			stepSize: 1
			suffix: " °C"
			writeAccessLevel: PluginAccessLevel.User
		}

		PluginListSpinBox {
			id: p4
			text: "Output"
			dataItem.serviceType: "switch"
			dataItem.deviceInstance: root.fanInstance
			dataItem.path: "/SwitchableOutput/c4_p/Dimming"
			from: 0
			to: 100
			stepSize: 1
			suffix: " %"
			writeAccessLevel: PluginAccessLevel.User
		}

		PluginSettingsListHeader {
			text: "Point 5"
		}

		PluginListSpinBox {
			id: t5
			text: "Temperature"
			dataItem.serviceType: "switch"
			dataItem.deviceInstance: root.fanInstance
			dataItem.path: "/SwitchableOutput/c5_t/Dimming"
			from: 20
			to: 90
			stepSize: 1
			suffix: " °C"
			writeAccessLevel: PluginAccessLevel.User
		}

		PluginListSpinBox {
			id: p5
			text: "Output"
			dataItem.serviceType: "switch"
			dataItem.deviceInstance: root.fanInstance
			dataItem.path: "/SwitchableOutput/c5_p/Dimming"
			from: 0
			to: 100
			stepSize: 1
			suffix: " %"
			writeAccessLevel: PluginAccessLevel.User
		}

		PluginSettingsListHeader {
			text: "Cooling down"
		}

		PluginListSpinBox {
			text: "Hysteresis"
			caption: "The output is only reduced after the temperature has fallen this many degrees below the curve"
			dataItem.serviceType: "switch"
			dataItem.deviceInstance: root.fanInstance
			dataItem.path: "/SwitchableOutput/c_hyst/Dimming"
			from: 0
			to: 10
			stepSize: 0.5
			decimals: 1
			suffix: " K"
			writeAccessLevel: PluginAccessLevel.User
		}
	}
}
