import SwiftUI

struct RunMapView: View {
    let detail: RunDetail
    let index: Int
    let preferences: Preferences
    var body: some View {
        Canvas { context, size in
            let map = detail.header.map
            guard map.bounds.count == 4 else { return }
            let bounds = map.bounds
            let spanX = max(bounds[2]-bounds[0], 1), spanY = max(bounds[3]-bounds[1], 1)
            let scale = min(size.width / spanX, size.height / spanY) * 0.94
            let offsetX = (size.width-spanX*scale)/2, offsetY = (size.height-spanY*scale)/2
            func pt(_ x: Double, _ y: Double) -> CGPoint {
                CGPoint(x: offsetX+(x-bounds[0])*scale, y: size.height-offsetY-(y-bounds[1])*scale)
            }
            func poly(_ values: [[Double]]) -> Path {
                var path = Path(); var started = false
                for xy in values where xy.count >= 2 {
                    let p = pt(xy[0],xy[1]); if !started { path.move(to:p); started = true } else { path.addLine(to:p) }
                }
                path.closeSubpath(); return path
            }
            func circle(_ point: CGPoint, _ radius: CGFloat) -> Path {
                Path(ellipseIn: CGRect(x:point.x-radius,y:point.y-radius,width:radius*2,height:radius*2))
            }
            context.fill(Path(CGRect(origin:.zero,size:size)), with:.color(Color(red:0.94,green:0.965,blue:0.98)))
            for road in map.drivable { context.fill(poly(road), with:.color(.white)) }
            for building in map.buildings {
                context.fill(poly(building.polygon), with:.color(Color(red:0.80,green:0.85,blue:0.91)))
                context.stroke(poly(building.polygon), with:.color(Color(red:0.66,green:0.73,blue:0.82)), lineWidth:1)
            }
            if preferences.zones {
                for zone in map.zones {
                    let color: Color = zone.type == "forbidden" ? VektorStyle.red : zone.type == "speed_limit" ? .orange : .indigo
                    context.fill(poly(zone.polygon), with:.color(color.opacity(0.13)))
                }
            }
            if preferences.route, !detail.ticks.isEmpty {
                var path = Path(); let last = min(max(index,0),detail.ticks.count-1)
                let strideValue = max(1, detail.ticks.count / 800)
                for i in Swift.stride(from:0,through:last,by:strideValue) {
                    let t = detail.ticks[i], p = pt(t.x,t.y)
                    if i == 0 { path.move(to:p) } else { path.addLine(to:p) }
                }
                let tick = detail.ticks[last]; path.addLine(to:pt(tick.x,tick.y))
                context.stroke(path, with:.color(VektorStyle.blue), style:StrokeStyle(lineWidth:3,lineCap:.round,lineJoin:.round,dash:[7,5]))
            }
            if preferences.estimate, !detail.ticks.isEmpty {
                var path = Path(), started = false
                let last = min(max(index,0),detail.ticks.count-1)
                for i in Swift.stride(from:0,through:last,by:max(1,detail.ticks.count/500)) {
                    guard let pose = detail.ticks[i].pe, pose.count >= 2 else { continue }
                    let p = pt(pose[0],pose[1]); if !started { path.move(to:p); started = true } else { path.addLine(to:p) }
                }
                context.stroke(path, with:.color(.cyan.opacity(0.65)), lineWidth:1.3)
            }
            for (key, point) in detail.header.points {
                let p = pt(point.x,point.y)
                context.fill(circle(p,7),with:.color(VektorStyle.blue))
                context.stroke(circle(p,7),with:.color(.white),lineWidth:2.5)
                if preferences.labels {
                    let label = Text(placeName(key)).font(.system(size:11,weight:.semibold)).foregroundColor(VektorStyle.ink)
                    let labelPoint = CGPoint(x: p.x, y: p.y + (key == "shop_b" || key == "charger" ? 19 : -18))
                    let width: CGFloat = key == "charger" ? 70 : 54
                    let background = Path(roundedRect: CGRect(x: labelPoint.x-width/2, y: labelPoint.y-9, width: width, height: 18), cornerRadius: 5)
                    context.fill(background, with: .color(.white.opacity(0.82)))
                    context.draw(label,at:labelPoint)
                }
            }
            guard !detail.ticks.isEmpty else { return }
            let tick = detail.ticks[min(max(index,0),detail.ticks.count-1)]
            let p = pt(tick.x,tick.y)
            context.fill(circle(p,11),with:.color(.white))
            context.fill(circle(p,8),with:.color(tick.st == "lost" || tick.st == "estop" ? VektorStyle.red : VektorStyle.blue))
            if preferences.pedestrians {
                for person in tick.peds ?? [] where person.count >= 2 {
                    context.fill(circle(pt(person[0],person[1]),5),with:.color(VektorStyle.red))
                }
            }
        }
        .aspectRatio(1.25, contentMode:.fit)
        .clipShape(RoundedRectangle(cornerRadius:5))
        .accessibilityLabel("Карта площадки и траектория прогона")
    }
}
