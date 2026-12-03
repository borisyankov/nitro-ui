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
    let status: Int32
    do {
      guard let raw = environment["NITRO_PERF_LAYOUT_PASSES"], let iterations = UInt(raw),
            iterations == 128 || iterations == 136 else {
        throw BenchmarkError.invalidLayoutPasses
      }
      result = try measure(sample: sample, iterations: iterations, container: container)
      status = EXIT_SUCCESS
    } catch {
      result = ["sample": sample, "error": String(describing: error)]
      status = EXIT_FAILURE
    }
    do {
      let data = try JSONSerialization.data(withJSONObject: result)
      try data.write(to: destination, options: .atomic)
    } catch {
      NSLog("Cannot write benchmark result at %@: %@", destination.path, error.localizedDescription)
      exit(EXIT_FAILURE)
    }
    exit(status)
  }

  private func measure(sample: String, iterations: UInt, container: UIView) throws -> [String: Any] {
    let name = "layout-update"
    let workload = LayoutWorkload(container: container)
    workload.runIterations(4)
    let before = workload.appliedLeafFrames
    let window = try ThreadBenchmark(name: name)
    workload.runIterations(iterations)
    let result = try window.end()
    let applied = workload.appliedLeafFrames - before
    let expected = workload.leafCount * iterations
    guard workload.hasExpectedFrames, applied == expected else {
      throw BenchmarkError.incorrectLayout(applied: applied, expected: expected)
    }
    let elapsedNs = result.elapsedMs * 1_000_000
    let threadCpuNs = result.threadCpuMs * 1_000_000
    return [
      "sample": sample, "processId": ProcessInfo.processInfo.processIdentifier,
      "workload": name, "thread": "main", "threadId": result.threadId,
      "metrics": ["elapsedNs": Int64(elapsedNs.rounded()), "threadCpuNs": Int64(threadCpuNs.rounded())],
      "countersAvailable": result.countersAvailable, "counterErrno": result.counterErrno,
      "iterations": iterations, "leafCount": workload.leafCount,
      "appliedLeafFrames": applied, "verified": true,
    ]
  }

  private enum BenchmarkError: Error {
    case invalidLayoutPasses
    case incorrectLayout(applied: UInt, expected: UInt)
  }
}
