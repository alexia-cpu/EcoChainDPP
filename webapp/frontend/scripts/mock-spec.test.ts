// @vitest-environment node
import { describe, expect, it } from 'vitest'
import { applyExamples } from './mock-spec.mjs'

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
