import { useEffect } from 'react'
import { useAuth } from '../../auth/AuthContext'
import { preloadYoloModel } from './useYoloClassifier'

/**
 * Precarrega el model YOLO quan inicia sessió
 * un usuari amb el rol RECYCLING_POINT.
 */
export function YoloModelPreloader() {

    const { user } = useAuth()

    const isRecyclingPoint = user?.roles.includes('RECYCLING_POINT') ?? false

    useEffect(() => {

        // Només precarreguem el model per als punts de reciclatge
        if (!isRecyclingPoint) {
            return
        }

        console.log('Iniciant precàrrega del model YOLO...')

        preloadYoloModel().catch((error) => { //Funcio que tenim a useYoloClassifier.ts
            console.error(
                'Error precarregant el model YOLO:',
                error
            )
        })

    }, [isRecyclingPoint])

    // Aquest component no necessita mostrar cap element visual
    return null
}
