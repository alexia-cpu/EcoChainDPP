// @vitest-environment node
import { describe, expect, it } from 'vitest'
import { applyExamples, rebaseRefs } from './mock-spec.mjs'

const spec = () => ({
  paths: {
    '/users/me': {
      get: {
        operationId: 'getMe',
        responses: { '200': { content: { 'application/json': { schema: { type: 'object' } } } } },
      },
    },
  },
})

describe('applyExamples', () => {
  it('injects an example into the matching operation response', () => {
    const out = applyExamples(spec(), { getMe: { '200': { displayName: 'Demo' } } })
    const media = out.paths['/users/me'].get.responses['200'].content['application/json']
    expect(media.examples).toEqual({ demo: { value: { displayName: 'Demo' } } })
  })

  it('does not modify the input spec', () => {
    const input = spec()
    applyExamples(input, { getMe: { '200': { displayName: 'Demo' } } })
    expect(input.paths['/users/me'].get.responses['200'].content['application/json']).not.toHaveProperty('examples')
  })

  it('rejects an operationId that is not in the spec', () => {
    expect(() => applyExamples(spec(), { nope: { '200': {} } })).toThrow(/nope/)
  })

  it('rejects a status the operation does not declare', () => {
    expect(() => applyExamples(spec(), { getMe: { '201': {} } })).toThrow(/getMe 201/)
  })
})

describe('rebaseRefs', () => {
  const from = '/r/pt2-dpp-api/api'
  const to = '/r/webapp/frontend/mock'
  const doc = () => ({
    components: {
      schemas: {
        Dpp: { $ref: '../schemas/dpp.schema.json' },
        PackagingType: { $ref: '../schemas/dpp.schema.json#/$defs/PackagingType' },
        Local: { $ref: '#/components/schemas/Dpp' },
        List: { type: 'array', items: [{ $ref: '../schemas/dte.schema.json' }] },
      },
    },
  })

  it('re-expresses external refs relative to the output folder', () => {
    const s = rebaseRefs(doc(), from, to).components.schemas
    expect(s.Dpp.$ref).toBe('../../../pt2-dpp-api/schemas/dpp.schema.json')
    expect(s.List.items[0].$ref).toBe('../../../pt2-dpp-api/schemas/dte.schema.json')
  })

  it('keeps the fragment of an external ref', () => {
    const s = rebaseRefs(doc(), from, to).components.schemas
    expect(s.PackagingType.$ref).toBe('../../../pt2-dpp-api/schemas/dpp.schema.json#/$defs/PackagingType')
  })

  it('leaves local refs alone and does not modify its input', () => {
    const input = doc()
    const s = rebaseRefs(input, from, to).components.schemas
    expect(s.Local.$ref).toBe('#/components/schemas/Dpp')
    expect(input.components.schemas.Dpp.$ref).toBe('../schemas/dpp.schema.json')
  })
})
