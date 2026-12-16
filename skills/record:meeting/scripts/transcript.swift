// Read only a specified Tencent Meeting window region. No images are saved.
import Foundation
import ScreenCaptureKit
import Vision

func fail(_ message: String) -> Never {
    FileHandle.standardError.write(Data((message + "\n").utf8))
    exit(1)
}

@main struct Transcript {
    static func main() async {
        guard #available(macOS 14, *) else { fail("需要 macOS 14 或更高版本") }
        let args = Array(CommandLine.arguments.dropFirst())
        guard args == ["list"] || args.count == 5 else { fail("用法 list 或 窗口ID 左 上 宽 高（比例 0 到 1）") }
        guard CGPreflightScreenCaptureAccess() else { fail("当前进程没有屏幕录制权限，未采集") }
        do {
            let content = try await SCShareableContent.excludingDesktopWindows(true, onScreenWindowsOnly: true)
            let windows = content.windows.filter {
                $0.owningApplication?.bundleIdentifier == "com.tencent.meeting" && $0.frame.width > 100 && $0.frame.height > 60
            }
            if args == ["list"] {
                for w in windows {
                    print(w.windowID, Int(w.frame.width), Int(w.frame.height), w.title ?? "")
                }
                if windows.isEmpty { fail("未找到可见腾讯会议窗口") }
                return
            }
            guard let id = UInt32(args[0]), let window = windows.first(where: { $0.windowID == id })
            else { fail("目标腾讯会议窗口已不可见") }
            let rect = args.dropFirst().compactMap { Double($0) }
            guard rect.count == 4, rect[0] >= 0, rect[1] >= 0, rect[2] > 0, rect[3] > 0,
                  rect[0]+rect[2] <= 1, rect[1]+rect[3] <= 1 else { fail("无效的逐字稿区域") }
            let config = SCStreamConfiguration()
            config.showsCursor = false
            config.ignoreShadowsSingleWindow = true
            config.width = Int(window.frame.width * 2)
            config.height = Int(window.frame.height * 2)
            let image = try await SCScreenshotManager.captureImage(
                contentFilter: SCContentFilter(desktopIndependentWindow: window), configuration: config)
            let crop = CGRect(x: rect[0] * Double(image.width), y: rect[1] * Double(image.height),
                              width: rect[2] * Double(image.width), height: rect[3] * Double(image.height))
            guard let region = image.cropping(to: crop) else { fail("无法裁切逐字稿") }
            let request = VNRecognizeTextRequest()
            request.recognitionLanguages = ["zh-Hans", "en-US"]
            request.recognitionLevel = .accurate
            try VNImageRequestHandler(cgImage: region).perform([request])
            let lines = (request.results ?? []).compactMap { $0.topCandidates(1).first?.string }
            guard !lines.isEmpty else { fail("没有识别到文字") }
            print(lines.joined(separator: "\n"))
        } catch { fail(error.localizedDescription) }
    }
}
