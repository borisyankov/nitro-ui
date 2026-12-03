import Link from 'next/link'
import hover from './button-hover.module.css'
import closing from './closing.module.css'
import { CodeCard } from './code-sample'
import sample from './code-sample.module.css'
import { CopyCommand } from './copy-command'
import { Dither, type DitherArt } from './dither'
import { createCommand, Hero } from './hero'
import { cheetahLinesCopyTop, cheetahLinesLow, cheetahLinesPlacement, cheetahLinesSlowVideo } from './hero-art'
import { Timeline } from './how-it-works'
import { TokenCost } from './token-cost'
import { ArrowIcon, ReasonIcon } from './icons'
import styles from './site.module.css'

/** The hero's line art cropped to the waves above the cheetah, so the page ends on the lines it opens with. */
const closingArt: DitherArt = { src: '/art/cheetah-lines.jpg', top: 0.2, levels: [0.25, 0.9], ink: true }

export function LandingPage() {
  return (
    <>
      <Hero
        art={cheetahLinesLow}
        heroStyle="fade"
        headingLevel="h1"
        artPlacement={cheetahLinesPlacement}
        copyTop={cheetahLinesCopyTop}
        video={cheetahLinesSlowVideo}
      />
      <MainThread />
      <CodeSample />
      <Why />
      <Closing />
    </>
  )
}

/** Why rendering on the main thread matters: one frame's timeline, then what it gets you in three APIs. */
function MainThread() {
  const payoffs = [
    {
      icon: 'list',
      api: 'List',
      title: 'No blank cells on a fast fling',
      detail:
        'Each row renders before it enters the screen, so users never see an empty placeholder, however fast they scroll.',
    },
    {
      icon: 'input',
      api: 'TextInput',
      title: 'Input masks without the flicker',
      detail:
        'Masks and formatting run on each keystroke before it reaches the screen, so the field never flashes unformatted text.',
    },
    {
      icon: 'gesture',
      api: 'Gestures',
      title: 'Gestures that follow your state',
      detail:
        'A gesture and your components always see the same state, so a swipe never acts on something that already changed.',
    },
  ] satisfies { icon: Parameters<typeof ReasonIcon>[0]['name']; api: string; title: string; detail: string }[]
  return (
    <section className={styles.band} id="how-it-works">
      <div className={`${styles.col} ${styles.sectionTop} ${styles.trailing}`}>
        <div className={styles.featureHead}>
          <h2>React runs where the views live</h2>
          <p>
            Your components run on the same thread as the native views. When someone scrolls, types or drags, React
            updates the screen before the next frame is drawn.
          </p>
        </div>
        <div className={`${styles.ruled} ${styles.three} ${styles.closed}`}>
          {payoffs.map((payoff) => (
            <div key={payoff.api} className={styles.lesson}>
              <span className={styles.cellHead}>
                <ReasonIcon name={payoff.icon} />
                <span className={styles.label}>{payoff.api}</span>
              </span>
              <h3>{payoff.title}</h3>
              <p>{payoff.detail}</p>
            </div>
          ))}
        </div>
        <Timeline marker="legend" />
      </div>
    </section>
  )
}

function Why() {
  const reasons = [
    {
      icon: 'typescript',
      title: 'TypeScript all the way',
      detail: 'The language coding agents write best, from your screens down to native module specs.',
    },
    {
      icon: 'react',
      title: 'It is React',
      detail: 'Components, hooks and state work the way people and agents already know them.',
    },
    {
      icon: 'skills',
      title: 'Skills in every app',
      detail: 'New apps ship agent skills that point to the SDK docs, so even small, fast models get it right.',
    },
  ] satisfies { icon: Parameters<typeof ReasonIcon>[0]['name']; title: string; detail: string }[]
  return (
    <section className={styles.band} id="why">
      <div className={`${styles.col} ${styles.sectionTop}`}>
        <div className={styles.featureHead}>
          <h2>Your agent already knows it</h2>
          <p>
            Agents use nearly half the tokens they spend on native. Fast refresh shortens the feedback loop, and the
            agent skills help them build fast apps by default.
          </p>
        </div>
        <TokenCost />
        <div className={`${styles.ruled} ${styles.three}`}>
          {reasons.map((reason) => (
            <div key={reason.title} className={styles.lesson}>
              <ReasonIcon name={reason.icon} />
              <h3>{reason.title}</h3>
              <p>{reason.detail}</p>
            </div>
          ))}
        </div>
      </div>
    </section>
  )
}

/** A shortened version of the screen in the docs' first-screen guide. */
function CodeSample() {
  return (
    <section className={styles.band}>
      <div className={`${styles.col} ${sample.landing}`}>
        <div className={styles.heading}>
          <h2>A native screen in one component</h2>
          <p>A real text field and a live preview of what you type, without touching Swift or Kotlin.</p>
          <Link className={`${styles.btn} ${styles.outline} ${hover.outlined}`} href="/docs/first-screen">
            Build your first screen
            <ArrowIcon />
          </Link>
        </div>
        <CodeCard header={false} numbers={false} />
      </div>
    </section>
  )
}

/**
 * The closing call to action; `art` swaps its picture for the playground's ideas
 * and `fade={false}` drops the fade into the page at its top.
 */
export function Closing({ art = closingArt, fade = true }: { art?: DitherArt; fade?: boolean }) {
  return (
    <section className={`${styles.band} ${styles.closing}`} id="get-started">
      <div className={`${styles.col} ${closing.col}`}>
        <div className={`${styles.art} ${closing.clip} ${fade ? '' : closing.noFade}`}>
          <Dither art={art} />
        </div>
        <div className={styles.closingCopy}>
          <h2>Start building</h2>
          <p className={styles.migrate}>
            Coming from React Native or Expo?{' '}
            <Link href="/docs/migrate-from-react-native">Read the migration guide</Link>
          </p>
          <div className={styles.actions}>
            <CopyCommand command={createCommand} />
            <Link className={`${styles.btn} ${styles.outline} ${styles.borderless} ${hover.outlined}`} href="/docs">
              Read the docs
            </Link>
          </div>
        </div>
      </div>
    </section>
  )
}
