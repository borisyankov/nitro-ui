import 'nitro-ui-runtime'
import { useEffect } from 'react'
import { it } from 'nitro-ui-harness'
import { Application, renderRoot, ViewController, Window } from 'nitro-ui-renderer'
import { ThreadBenchmark, type ThreadBenchmarkResult } from '@callstack/performance-analytics-react-nitro'
import { finishCollection, resetCollection } from '../../../../packages/nitro-ui-harness/src/collect'
import { execute, serializeError } from '../../../../packages/nitro-ui-harness/src/execute'
import { cleanup, HarnessRoot } from '../../../../packages/nitro-ui-harness/src/render'
import { prepareMount, prepareUpdate } from './render'

async function send(report: unknown) {
  const body = JSON.stringify(report)
  await fetch('http://127.0.0.1:19875/report', { method: 'POST', body: body })
}

async function run() {
  const framework: unknown = Reflect.get(globalThis, '__nitroUIFramework')
  if (__DEV__ || typeof framework !== 'object' || framework === null || !('id' in framework) || typeof framework.id !== 'string') {
    throw new Error('Expected the compiled production Static Hermes framework')
  }
  const collected = resetCollection()
  const windows: ThreadBenchmarkResult[] = []
  for (const [name, prepare] of [['mount', prepareMount], ['update', prepareUpdate]] as const) {
    it(name, async () => {
      const scenario = await prepare()
      const timer = new ThreadBenchmark(name)
      await scenario.run()
      const result = timer.end()
      await scenario.verify()
      windows.push(result)
    })
  }
  finishCollection()
  const tests: { name: string[], status: string, errors: unknown }[] = []
  const errors = await execute(collected, {
    testNamePattern: undefined, testTimeout: 60000,
    async onTestStart() {},
    async onTestResult(name, status, _, errors) {
      tests.push({ name: name, status: status, errors: errors })
    },
    afterEachTest: cleanup, takeUncaughtErrors: () => [],
  })
  await send({ frameworkId: framework.id, tests: tests, errors: errors, windows: windows })
}

function SmokeRoot() {
  useEffect(() => {
    run().catch((error: unknown) => send({ error: serializeError(error) }))
  }, [])
  return <HarnessRoot />
}

Application.registerRoot((scene) => {
  const controller = new ViewController()
  renderRoot(<SmokeRoot />, controller)
  return new Window(scene, controller)
})
