import type { Classification } from '../../api/endpoints'

/**
 * THE SPOT FOR THE ML MODEL (PT1). Nothing else in the app knows where the classification comes from.
 *
 * The recycling point's scanner (/identify) reads the item's QR from the live camera and calls
 * `classify` with the same frame (ImageData, up to 640 px wide). Replace `null` with a function that:
 * - runs the model in the browser (load the .tflite from `public/`, e.g. fetch('/models/…'));
 * - resolves to { materialCategory, confidence, modelVersion }, where materialCategory is one of
 *   plastic, glass, cardboard, metal, battery, clothes and confidence is a number from 0 to 1;
 * - rejects with an Error whose message can be shown to staff (e.g. "Model not loaded");
 * - does NOT call the API: /recycle sends the only POST /recycling/deposits, with this result.
 *
 * While it is null, the point can read QR codes but the app says recognition isn't available yet.
 */
export const classify: ((frame: ImageData) => Promise<Classification>) | null = null
