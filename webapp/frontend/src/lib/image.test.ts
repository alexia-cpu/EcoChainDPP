import { expect, it } from 'vitest'
import { fitWithin } from './image'

it('fits the longest side within 1280 px without upscaling', () => {
  expect(fitWithin(4000, 3000)).toEqual({ width: 1280, height: 960 })
  expect(fitWithin(3000, 4000)).toEqual({ width: 960, height: 1280 })
  expect(fitWithin(800, 600)).toEqual({ width: 800, height: 600 })
})

it('fails with a PhotoError when the browser cannot draw the photo', async () => {
  const { PhotoError, toJpeg } = await import('./image')
  HTMLCanvasElement.prototype.getContext = (() => null) as never
  await expect(toJpeg(document.createElement('canvas'), 10, 10)).rejects.toBeInstanceOf(PhotoError)
})
