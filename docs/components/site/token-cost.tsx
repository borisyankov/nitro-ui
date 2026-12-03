import type { CSSProperties } from 'react'
import styles from './token-cost.module.css'
import site from './site.module.css'

// The agent section's chart: an agent's token cost on native against NitroUI,
// with the share from the launch graphics.

/** NitroUI's token cost as a percentage of the native app's. */
const nitroShare = 54

/** One bar on the chart, `share` percent of the full width. */
function Bar({ label, share, accent = false }: { label: string; share: number; accent?: boolean }) {
  const width: CSSProperties & Record<'--share', string> = { '--share': `${share}%` }
  return (
    <div className={styles.row}>
      <span className={site.label}>{label}</span>
      <div className={styles.track}>
        <div className={`${styles.bar} ${accent ? styles.accent : ''}`} style={width} />
      </div>
    </div>
  )
}

export function TokenCost() {
  return (
    <figure className={styles.chart}>
      <div className={styles.bracketLine} aria-hidden>
        <span className={site.label}>Token cost</span>
      </div>
      <div className={styles.rows}>
        <Bar label="Native" share={100} />
        <Bar label="NitroUI" share={nitroShare} accent />
      </div>
      <figcaption className={styles.srOnly}>
        Agents use about {nitroShare}% of the tokens with NitroUI that they use on native.
      </figcaption>
    </figure>
  )
}
