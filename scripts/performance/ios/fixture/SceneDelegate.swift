import UIKit

final class SceneDelegate: UIResponder, UIWindowSceneDelegate {
  var window: UIWindow?
  private var started = false

  func scene(_ scene: UIScene, willConnectTo session: UISceneSession, options: UIScene.ConnectionOptions) {
    guard let scene = scene as? UIWindowScene else { return }
    let window = UIWindow(windowScene: scene)
    window.rootViewController = UIViewController()
    self.window = window
    window.makeKeyAndVisible()
  }

  func sceneDidBecomeActive(_ scene: UIScene) {
    guard !started, let container = window?.rootViewController?.view else { return }
    let environment = ProcessInfo.processInfo.environment
    guard let sample = environment["NITRO_PERF_SAMPLE"], UUID(uuidString: sample) != nil else { return }
    started = true
    let documents = URL.documentsDirectory
    let destination = documents.appendingPathComponent("nitro-perf-\(sample).json")
    let result: [String: Any]
    do {
      let raw = environment["NITRO_PERF_WORK_MULTIPLIER"] ?? "1"
      guard let multiplier = Int(raw), (1...2).contains(multiplier) else {
        throw BenchmarkError.invalidMultiplier
      }
      result = try measure(sample: sample, multiplier: multiplier, container: container)
    } catch {
      result = ["sample": sample, "error": String(describing: error)]
    }
    do {
      let data = try JSONSerialization.data(withJSONObject: result)
      try data.write(to: destination, options: .atomic)
    } catch {
      NSLog("Cannot write benchmark result at %@: %@", destination.path, error.localizedDescription)
    }
  }

  private func measure(sample: String, multiplier: Int, container: UIView) throws -> [String: Any] {
    let name = "layout-update"
    let workload = LayoutWorkload(container: container)
    workload.runIterations(4)
    let before = workload.appliedLeafFrames
    let iterations = 128 * multiplier
    let window = try ThreadBenchmark(name: name)
    workload.runIterations(UInt(iterations))
    let result = try window.end()
    let applied = workload.appliedLeafFrames - before
    let expected = workload.leafCount * UInt(iterations)
    guard workload.hasExpectedFrames, applied == expected else {
      throw BenchmarkError.incorrectLayout(applied: applied, expected: expected)
    }
    let elapsedNs = result.elapsedMs * 1_000_000
    let threadCpuNs = result.threadCpuMs * 1_000_000
    return [
      "sample": sample, "workload": name, "thread": "main", "threadId": result.threadId,
      "metrics": ["elapsedNs": Int64(elapsedNs.rounded()), "threadCpuNs": Int64(threadCpuNs.rounded())],
      "countersAvailable": result.countersAvailable, "counterErrno": result.counterErrno,
      "workMultiplier": multiplier, "iterations": iterations, "leafCount": workload.leafCount,
      "appliedLeafFrames": applied, "verified": true,
    ]
  }

  private enum BenchmarkError: Error {
    case invalidMultiplier
    case incorrectLayout(applied: UInt, expected: UInt)
  }
}
