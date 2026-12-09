/**
 * Canonical sensor ids for Dehloran.
 *
 * Shape is `{wellId}.{variableKey}` (example: `DEH-01.thp`). The tag catalog
 * seeds the same ids, and ingestion rejects anything that is not in the catalog.
 */
import { tagCatalogAPI } from '../api/services'
import { DEHLORAN_WELLS, SENSOR_VARIABLES } from './dehloranField'

export function sensorTagId(wellId: string, variableKey: string): string {
  return `${wellId}.${variableKey}`
}

export type SensorOption = {
  sensor_id: string
  label: string
}

export function fallbackSensorOptions(): SensorOption[] {
  return DEHLORAN_WELLS.flatMap((well) =>
    SENSOR_VARIABLES.map((variable) => ({
      sensor_id: sensorTagId(well.id, variable.key),
      label: `${well.nameFa} · ${variable.nameFa}`,
    })),
  )
}

/** Prefer the tag catalog. Fall back to the local field definition when the API is down. */
export async function loadSensorOptions(): Promise<SensorOption[]> {
  try {
    const data = await tagCatalogAPI.getTags({ status: 'active' })
    const tags = Array.isArray(data?.tags) ? data.tags : []
    if (tags.length > 0) {
      return tags.map((tag: { tag_id: string; description?: string; sensor_type?: string; well_name?: string }) => ({
        sensor_id: tag.tag_id,
        label: [tag.well_name, tag.description || tag.sensor_type].filter(Boolean).join(' · '),
      }))
    }
  } catch {
    /* catalog offline: keep the demo usable */
  }
  return fallbackSensorOptions()
}
