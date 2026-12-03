import type { CSSProperties } from 'react'
import styles from './how-it-works.module.css'
import site from './site.module.css'

// One frame on the main thread, with the JavaScript and native parts told apart.
// The landing page shows the timeline; the playground also tries it as its own section.

export const mainThread = {
  title: 'Rendering on the main thread',
  detail:
    'React updates native views synchronously on the main thread, the way platform code does. Nothing waits on an async render pass.',
}
export const nitro = {
  title: 'Native calls through Nitro',
  detail: 'Swift and Kotlin modules are called through typed bindings that Nitro generates from your TypeScript spec.',
}

/** The section's heading; `centered` sets it in the middle of the column instead of on the left. */
export function Heading({ centered = false }: { centered?: boolean }) {
  return (
    <div className={centered ? `${site.featureHead} ${styles.centeredHeading}` : site.featureHead}>
      <h2>How it works</h2>
    </div>
  )
}

/** Both points, side by side; `stacked` sets them one under the other for a narrow column. */
export function Points({ stacked = false }: { stacked?: boolean }) {
  return (
    <div className={stacked ? styles.pointsStacked : styles.points}>
      {[mainThread, nitro].map((point) => (
        <div key={point.title} className={styles.point}>
          <h3>{point.title}</h3>
          <p>{point.detail}</p>
        </div>
      ))}
    </div>
  )
}

/** A block on the timeline, placed by its start and width as percentages of the frame. */
function Block({ from, width, label, native = false }: { from: number; width: number; label: string; native?: boolean }) {
  const place: CSSProperties & Record<'--from' | '--width', string> = { '--from': `${from}%`, '--width': `${width}%` }
  return (
    <div className={`${styles.block} ${native ? styles.blockNative : ''}`} style={place}>
      {label}
    </div>
  )
}

/** Which side runs a stretch of the frame, drawn under the blocks it spans. */
function Zone({ from, width, label, native = false }: { from: number; width: number; label: string; native?: boolean }) {
  const place: CSSProperties & Record<'--from' | '--width', string> = { '--from': `${from}%`, '--width': `${width}%` }
  return (
    <div className={`${styles.zone} ${native ? styles.zoneNative : ''}`} style={place}>
      <span className={styles.mono}>{label}</span>
    </div>
  )
}

/**
 * The main thread as one frame's timeline. `brackets` marks the JavaScript and
 * native stretches under the blocks; `legend` keys the block colours instead.
 */
export function Timeline({ marker }: { marker: 'brackets' | 'legend' }) {
  return (
    <div className={styles.frame} aria-hidden>
      <div className={styles.bracketLine}>
        <span className={styles.mono}>One frame on the main thread</span>
      </div>
      <div className={styles.track}>
        <Block from={0} width={12} label="Tap" native />
        <Block from={12} width={30} label="React renders" />
        <Block from={42} width={16} label="Commit" />
        <Block from={58} width={22} label="UIKit updates" native />
        <span className={`${styles.mono} ${styles.idle}`}>Idle</span>
        <div className={styles.sweep} />
      </div>
      {marker === 'brackets' ? (
        <div className={styles.zones}>
          <Zone from={0} width={12} label="Native" native />
          <Zone from={12} width={46} label="JavaScript" />
          <Zone from={58} width={22} label="Native" native />
        </div>
      ) : (
        <div className={styles.legend}>
          <span className={`${styles.mono} ${styles.legendItem}`}>
            <span className={styles.swatch} />
            JavaScript
          </span>
          <span className={`${styles.mono} ${styles.legendItem}`}>
            <span className={`${styles.swatch} ${styles.swatchNative}`} />
            Native
          </span>
        </div>
      )}
    </div>
  )
}

/** The timeline and both points as a section. Without `heading`, the timeline opens the section on its own. */
export function OneFrame({ marker, id, heading = true }: { marker: 'brackets' | 'legend'; id?: string; heading?: boolean }) {
  return (
    <section className={site.band} id={id} aria-label={heading ? undefined : 'How it works'}>
      <div className={`${site.col} ${styles.column} ${heading ? styles.tightTop : styles.shortTop}`}>
        {heading && <Heading centered />}
        <Timeline marker={marker} />
        <Points />
      </div>
    </section>
  )
}
