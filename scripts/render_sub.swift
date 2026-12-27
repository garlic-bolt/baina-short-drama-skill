// 1080 宽竖屏字幕 PNG 渲染器（无 libass 环境的替代方案）
// 编译：swiftc -O render_sub.swift -o /tmp/render_sub
// 用法：/tmp/render_sub "字幕文本" 输出.png [字号] [画布宽] [画布高] [基线比例]
import Foundation
import AppKit
import CoreGraphics

let args = CommandLine.arguments
guard args.count >= 3 else {
    print("用法: render_sub \"文本\" out.png [字号=62] [W=1080] [H=1920] [baseY=0.80]")
    exit(1)
}
let text = args[1]
let outPath = args[2]
let fontSize = CGFloat(Double(args.count > 3 ? args[3] : "62") ?? 62)
let W = Int(args.count > 4 ? args[4] : "1080") ?? 1080
let H = Int(args.count > 5 ? args[5] : "1920") ?? 1920
let baseRatio = Double(args.count > 6 ? args[6] : "0.80") ?? 0.80

let cx = CGFloat(W)
let cy = CGFloat(H)
guard let ctx = CGContext(data: nil, width: W, height: H, bitsPerComponent: 8, bytesPerRow: 0,
                          space: CGColorSpaceCreateDeviceRGB(),
                          bitmapInfo: CGImageAlphaInfo.premultipliedLast.rawValue) else {
    exit(2)
}
ctx.clear(CGRect(x: 0, y: 0, width: cx, height: cy))

// 字体：优先粗黑体，逐个试
var font: NSFont = NSFont.systemFont(ofSize: fontSize, weight: .bold)
for name in ["Hiragino Sans GB W6", "STHeitiSC-Medium", "PingFangSC-Semibold"] {
    if let f = NSFont(name: name, size: fontSize) { font = f; break }
}

let shadow = NSShadow()
shadow.shadowColor = NSColor.black.withAlphaComponent(0.75)
shadow.shadowBlurRadius = 8
shadow.shadowOffset = NSSize(width: 0, height: -2)

let attrs: [NSAttributedString.Key: Any] = [
    .font: font,
    .foregroundColor: NSColor.white,
    .strokeColor: NSColor.black,
    .strokeWidth: -5.5,
    .shadow: shadow,
]
let attr = NSAttributedString(string: text, attributes: attrs)
let line = CTLineCreateWithAttributedString(attr)
let bounds = CTLineGetBoundsWithOptions(line, .useOpticalBounds)
let textW = bounds.width
let textH = font.ascender - font.descender

// 基线位置（CoreGraphics 原点在左下；baseRatio 表示从画面顶部往下数的位置）
let baseY = cy * CGFloat(1.0 - baseRatio)
let originX = (cx - textW) / 2 - bounds.minX
let originY = baseY + font.descender * 0.5

ctx.textPosition = CGPoint(x: originX, y: originY)
CTLineDraw(line, ctx)

// 调试：如果要在图上看安全区可打开
// ctx.setStrokeColor(CGColor(red:1,green:0,blue:0,alpha:0.5)); ctx.stroke(CGRect(x:96,y:0,width:cx-192,height:cy))

guard let img = ctx.makeImage() else { exit(3) }
let rep = NSBitmapImageRep(cgImage: img)
guard let data = rep.representation(using: .png, properties: [:]) else { exit(4) }
try? data.write(to: URL(fileURLWithPath: outPath))
print("ok \(outPath) \(Int(textW))x\(Int(textH)) baseY=\(Int(baseY))")
