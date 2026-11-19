import type { Classification } from '../../api/endpoints'
import { classifyImageData } from '../scan/useYoloClassifier'

export const classify: ((frame: ImageData) => Promise<Classification>) | null = async (frame) => {
  const prediction = await classifyImageData(frame)
  return {
    materialCategory: prediction.category,
    confidence: prediction.confidence,
    //modelVersion: 'yolo26n-cls_v1.0',
    modelVersion: 'yolo26s-cls_v1.5',
  }
}