import AVFoundation
import CoreGraphics
import CoreVideo
import ImageIO
import Foundation

func fail(_ message: String) -> Never {
    fputs("video_node: \(message)\n", stderr)
    exit(2)
}

let args = CommandLine.arguments
guard args.count >= 7 else {
    fail("usage: video_node.swift <out.mp4> <seconds> <fps> <width> <height> <image> [image ...]")
}

let outputURL = URL(fileURLWithPath: args[1])
guard !FileManager.default.fileExists(atPath: outputURL.path) else {
    fail("output already exists: \(outputURL.path)")
}
guard let seconds = Int(args[2]), seconds >= 10, seconds <= 30,
      let fps = Int(args[3]), fps == 25 || fps == 30,
      let width = Int(args[4]), let height = Int(args[5]), width >= 720, height >= 720,
      width <= 1920, height <= 1920 else {
    fail("invalid duration, frame rate, or dimensions")
}
let imageURLs = args.dropFirst(6).map { URL(fileURLWithPath: $0) }
guard imageURLs.count >= 3 && imageURLs.count <= 8 else {
    fail("provide 3–8 images")
}

let images: [CGImage] = imageURLs.compactMap { url in
    guard let source = CGImageSourceCreateWithURL(url as CFURL, nil),
          let image = CGImageSourceCreateImageAtIndex(source, 0, nil) else {
        fail("could not read image: \(url.path)")
    }
    return image
}
guard images.count == imageURLs.count else { fail("one or more input images are invalid") }

let writer: AVAssetWriter
do {
    writer = try AVAssetWriter(outputURL: outputURL, fileType: .mp4)
} catch {
    fail("could not create MP4 writer: \(error.localizedDescription)")
}

let bitrate = 3_200_000
let settings: [String: Any] = [
    AVVideoCodecKey: AVVideoCodecType.h264,
    AVVideoWidthKey: width,
    AVVideoHeightKey: height,
    AVVideoCompressionPropertiesKey: [
        AVVideoAverageBitRateKey: bitrate,
        AVVideoExpectedSourceFrameRateKey: fps,
        AVVideoMaxKeyFrameIntervalKey: fps,
        AVVideoProfileLevelKey: AVVideoProfileLevelH264HighAutoLevel
    ]
]
let input = AVAssetWriterInput(mediaType: .video, outputSettings: settings)
input.expectsMediaDataInRealTime = false
let attributes: [String: Any] = [
    kCVPixelBufferPixelFormatTypeKey as String: kCVPixelFormatType_32ARGB,
    kCVPixelBufferWidthKey as String: width,
    kCVPixelBufferHeightKey as String: height,
    kCVPixelBufferCGImageCompatibilityKey as String: true,
    kCVPixelBufferCGBitmapContextCompatibilityKey as String: true
]
let adaptor = AVAssetWriterInputPixelBufferAdaptor(assetWriterInput: input, sourcePixelBufferAttributes: attributes)
guard writer.canAdd(input) else { fail("H.264 video input is not supported") }
writer.add(input)
guard writer.startWriting() else { fail("could not start MP4 writer: \(writer.error?.localizedDescription ?? "unknown error")") }
writer.startSession(atSourceTime: .zero)

let totalFrames = seconds * fps
let sceneSeconds = Double(seconds) / Double(images.count)
let fadeSeconds = min(0.35, sceneSeconds / 5.0)
let queue = DispatchQueue(label: "ecar.video.frames")
let finished = DispatchSemaphore(value: 0)
var frame = 0
var renderError: String?

input.requestMediaDataWhenReady(on: queue) {
    while input.isReadyForMoreMediaData && frame < totalFrames {
        guard let pool = adaptor.pixelBufferPool else {
            renderError = "pixel buffer pool is unavailable"
            input.markAsFinished()
            finished.signal()
            return
        }
        var maybeBuffer: CVPixelBuffer?
        let status = CVPixelBufferPoolCreatePixelBuffer(kCFAllocatorDefault, pool, &maybeBuffer)
        guard status == kCVReturnSuccess, let buffer = maybeBuffer else {
            renderError = "could not allocate a video frame"
            input.markAsFinished()
            finished.signal()
            return
        }
        CVPixelBufferLockBaseAddress(buffer, [])
        guard let base = CVPixelBufferGetBaseAddress(buffer),
              let context = CGContext(data: base, width: width, height: height, bitsPerComponent: 8,
                                      bytesPerRow: CVPixelBufferGetBytesPerRow(buffer),
                                      space: CGColorSpaceCreateDeviceRGB(),
                                      bitmapInfo: CGImageAlphaInfo.noneSkipFirst.rawValue | CGBitmapInfo.byteOrder32Little.rawValue) else {
            CVPixelBufferUnlockBaseAddress(buffer, [])
            renderError = "could not create graphics context"
            input.markAsFinished()
            finished.signal()
            return
        }

        let timeSeconds = Double(frame) / Double(fps)
        let currentIndex = min(Int(timeSeconds / sceneSeconds), images.count - 1)
        let inScene = timeSeconds - Double(currentIndex) * sceneSeconds
        let progress = min(max(inScene / max(sceneSeconds, 0.01), 0), 1)
        let zoom = 1.015 + progress * 0.015
        context.setFillColor(CGColor(gray: 0.035, alpha: 1))
        context.fill(CGRect(x: 0, y: 0, width: width, height: height))

        func draw(_ image: CGImage, alpha: CGFloat, zoomFactor: CGFloat) {
            let scale = max(CGFloat(width) / CGFloat(image.width), CGFloat(height) / CGFloat(image.height)) * zoomFactor
            let drawWidth = CGFloat(image.width) * scale
            let drawHeight = CGFloat(image.height) * scale
            let rect = CGRect(x: (CGFloat(width) - drawWidth) / 2,
                              y: (CGFloat(height) - drawHeight) / 2,
                              width: drawWidth, height: drawHeight)
            context.saveGState()
            context.setAlpha(alpha)
            context.draw(image, in: rect)
            context.restoreGState()
        }

        if currentIndex > 0 && inScene < fadeSeconds {
            let blend = CGFloat(inScene / fadeSeconds)
            draw(images[currentIndex - 1], alpha: 1 - blend, zoomFactor: 1.03)
            draw(images[currentIndex], alpha: blend, zoomFactor: zoom)
        } else {
            draw(images[currentIndex], alpha: 1, zoomFactor: zoom)
        }

        let pts = CMTime(value: Int64(frame), timescale: Int32(fps))
        let appended = adaptor.append(buffer, withPresentationTime: pts)
        CVPixelBufferUnlockBaseAddress(buffer, [])
        if !appended {
            renderError = "could not append frame: \(writer.error?.localizedDescription ?? "unknown error")"
            input.markAsFinished()
            finished.signal()
            return
        }
        frame += 1
    }
    if frame >= totalFrames {
        input.markAsFinished()
        writer.finishWriting { finished.signal() }
    }
}

finished.wait()
if let renderError { fail(renderError) }
guard writer.status == .completed else {
    fail("video export failed: \(writer.error?.localizedDescription ?? "unknown error")")
}
print("saved \(outputURL.path) (\(seconds)s, \(width)x\(height), H.264)")
