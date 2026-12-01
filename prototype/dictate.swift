import Foundation
import Speech
import AVFoundation

// Diktat mit Apples SpeechAnalyzer (macOS 26), vollstaendig lokal.
// Start: swift dictate.swift   (Mikrofon- und Spracherkennungs-Rechte erlauben)

@main
struct Dictate {
    static func main() async throws {
        let locale = Locale(identifier: "de-DE")

        // Transcriber: nur fertige Saetze ausgeben, keine Zwischenstaende
        let transcriber = SpeechTranscriber(
            locale: locale,
            transcriptionOptions: [],
            reportingOptions: [],
            attributeOptions: []
        )

        // Deutsches Modell herunterladen, falls es noch fehlt
        if let download = try await AssetInventory.assetInstallationRequest(supporting: [transcriber]) {
            try await download.downloadAndInstall()
        }

        let analyzer = SpeechAnalyzer(modules: [transcriber])
        let format = await SpeechAnalyzer.bestAvailableAudioFormat(compatibleWith: [transcriber])

        let (stream, continuation) = AsyncStream<AnalyzerInput>.makeStream()

        // Ergebnisse lesen und ausgeben
        Task {
            for try await result in transcriber.results {
                let text = String(result.text.characters)
                print(text)
                fflush(stdout)
            }
        }

        try await analyzer.start(inputSequence: stream)

        // Mikrofon abgreifen und in das passende Format wandeln
        let engine = AVAudioEngine()
        let input = engine.inputNode
        let inputFormat = input.outputFormat(forBus: 0)
        let converter = AVAudioConverter(from: inputFormat, to: format!)!

        input.installTap(onBus: 0, bufferSize: 4096, format: inputFormat) { buffer, _ in
            let frames = AVAudioFrameCount(
                Double(buffer.frameLength) * format!.sampleRate / inputFormat.sampleRate
            )
            guard let out = AVAudioPCMBuffer(pcmFormat: format!, frameCapacity: frames) else { return }
            var error: NSError?
            converter.convert(to: out, error: &error) { _, status in
                status.pointee = .haveData
                return buffer
            }
            continuation.yield(AnalyzerInput(buffer: out))
        }

        engine.prepare()
        try engine.start()
        print("Hoere zu. Beenden mit Strg+C.")

        // Programm am Leben halten
        try await Task.sleep(for: .seconds(60 * 60))
    }
}