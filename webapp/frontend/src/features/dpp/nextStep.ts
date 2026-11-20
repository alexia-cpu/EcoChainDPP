import type { DppRecord, LifecycleStatus, User } from '../../api/endpoints'

type Role = User['roles'][number]

export interface Step {
  roles: Role[]
  label: string
}

/** The supply-chain step each status allows, and who may take it (PT2 checks it again: 403/409). */
const NEXT_STEP: Partial<Record<LifecycleStatus, Step>> = {
  MANUFACTURED: { roles: ['MANUFACTURER', 'LOGISTICS'], label: 'Ship to store' },
  IN_TRANSIT: { roles: ['RETAILER'], label: 'Mark as received' },
  IN_STORE: { roles: ['RETAILER'], label: 'Mark as sold' },
}

/** The step this user can take on the DPP now, if any. */
export function nextStep(dpp: DppRecord, user: User | null): Step | null {
  const step = NEXT_STEP[dpp.status]
  return step && user?.roles.some((r) => step.roles.includes(r)) ? step : null
}
