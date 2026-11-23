//import * as ort from 'onnxruntime-web'
import type * as ort from 'onnxruntime-web' //Per donar suport també a WEB-GPU

type OrtRuntime =
    | typeof import('onnxruntime-web')
    | typeof import('onnxruntime-web/webgpu')
import type { MaterialCategory } from '../../api/endpoints'


const CLASSES: MaterialCategory[] = ['battery', 'cardboard', 'clothes', 'glass', 'metal', 'plastic']
const MODEL_INPUT_SIZE = 224

const MODEL_PATH = '/models/yolo26s-cls_v1.5.onnx'

export interface YoloPrediction {
  category: MaterialCategory
  confidence: number
  previewUrl: string
}

//Es guarda la sessió per tal que el model només es carregui una vegada
/*let session: ort.InferenceSession | null = null
async function getSession(): Promise<ort.InferenceSession> {
    if(!session){
        session = await ort.InferenceSession.create('/models/yolo26s-cls_v1.5.onnx', { //yolo26n-cls_v1.0_int8.onnx
            executionProviders: ['wasm'],
        })
        console.log('Model carregat. Inputs:', session.inputMetadata, 'Outputs:', session.outputMetadata) //PROVES!!
    }
    return session
}*/
//Funció per precarregar el model de ML:

// Sessió del model YOLO
let session: ort.InferenceSession | null = null

let ortRuntime: OrtRuntime | null = null //Runtime d'ONXX que tenim carregat

let activeProvider: 'webgpu' | 'wasm' | null = null //Quin provider estem utilitzant (webgpu o wasm(CPU))
// Promesa compartida per evitar càrregues simultànies
let sessionPromise: Promise<ort.InferenceSession> | null = null

// Escollim el runtime d'ONNX segons el suport del navegador i del dispositiu:

async function createSession(): Promise<ort.InferenceSession> {
    const gpuAvailable =
        typeof navigator !== 'undefined' &&
        'gpu' in navigator &&
        Boolean((navigator as Navigator & { gpu?: unknown }).gpu)
    // 1. Intentem utilitzar WebGPU
    if (gpuAvailable) {
        try {
            console.log('Intentant inicialitzar YOLO amb WebGPU...')
            const webgpuOrt = await import('onnxruntime-web/webgpu')
            ortRuntime = webgpuOrt
            const gpuSession = await webgpuOrt.InferenceSession.create(
                MODEL_PATH,
                {
                    executionProviders: ['webgpu', 'wasm'],
                }
            )
            activeProvider = 'webgpu'
            console.log('YOLO inicialitzat amb WebGPU')
            return gpuSession
        } catch (error) {
            console.warn(
                'No s ha pogut inicialitzar WebGPU. Utilitzarem WASM.',
                error
            )
        }
    }

    // 2. Alternativa: executar amb WASM
    console.log('Inicialitzant YOLO amb WASM...')
    const wasmOrt = await import('onnxruntime-web')
    ortRuntime = wasmOrt
    const cpuSession = await wasmOrt.InferenceSession.create(
        MODEL_PATH,
        {
            executionProviders: ['wasm'],
        }
    )
    activeProvider = 'wasm'
    console.log('YOLO inicialitzat amb WASM')
    return cpuSession
}


/*async function getSession(): Promise<ort.InferenceSession> {

    // Si el model ja està carregat, retornem la sessió
    if (session) {
        return session
    }

    // Si s'està carregant, reutilitzem la mateixa promesa
    if (!sessionPromise) {
        sessionPromise = ort.InferenceSession.create(
            '/models/yolo26s-cls_v1.5.onnx',
            {
                executionProviders: ['wasm'],
            }
        )
        .then((createdSession) => {
            session = createdSession
            console.log(
                'Model YOLO carregat.',
                'Inputs:', session.inputMetadata,
                'Outputs:', session.outputMetadata
            )
            return createdSession
        })
        .catch((error) => {
            // Si falla la càrrega, permetem tornar-ho a intentar
            sessionPromise = null
            throw error
        })
    }
    return sessionPromise
}*/

async function getSession(): Promise<ort.InferenceSession> {
    if (session) {
        return session
    }
    if (!sessionPromise) {
        sessionPromise = createSession()
            .then((createdSession) => {
                session = createdSession
                console.log(
                    'Model YOLO carregat. Provider:',
                    activeProvider
                )
                return createdSession
            })
            .catch((error) => {
                sessionPromise = null
                ortRuntime = null
                throw error
            })
    }
    return sessionPromise
}


// Funció pública per precarregar el model
export async function preloadYoloModel(): Promise<void> {

    console.time('YOLO - precàrrega del model')

    await getSession()

    console.timeEnd('YOLO - precàrrega del model')

    console.log('YOLO preparat per classificar')
}
//Fi test

function softmax(logits: Float32Array): number[] {
  const max = Math.max(...logits)
  const exps = Array.from(logits, (v) => Math.exp(v - max))
  const sum = exps.reduce((a, b) => a + b, 0)
  return exps.map((e) => e / sum)
}

//Rebem u8n fotograma i el classifiquem amb el model YOLO
export async function classifyImageData(frame: ImageData): Promise<YoloPrediction> {
    const inferenceSession = await getSession()

    //Posem el frame en un canva temporal
    const tempCanvas = document.createElement('canvas')
    tempCanvas.width = frame.width
    tempCanvas.height = frame.height
    tempCanvas.getContext('2d')!.putImageData(frame, 0, 0)


    //És possible que redimensonant el frame el YOLO es lii: retallem la imatge
    /*//Redimensionem a mida 224x224 (mida que accepta el model YOLO)
    const resizedCanvas = document.createElement('canvas')
    resizedCanvas.width = MODEL_INPUT_SIZE
    resizedCanvas.height = MODEL_INPUT_SIZE
    const ctx = resizedCanvas.getContext('2d')!
    ctx.drawImage(tempCanvas, 0, 0, MODEL_INPUT_SIZE, MODEL_INPUT_SIZE)

    const resizedData = ctx.getImageData(0,0, MODEL_INPUT_SIZE, MODEL_INPUT_SIZE).data
*/
    //Retallemm la imatge:
    const minSide = Math.min(frame.width, frame.height)
    const startX = (frame.width - minSide) / 2
    const startY = (frame.height - minSide) / 2

    const resizedCanvas = document.createElement('canvas')
    resizedCanvas.width = MODEL_INPUT_SIZE
    resizedCanvas.height = MODEL_INPUT_SIZE
    const ctx = resizedCanvas.getContext('2d')!

    ctx.drawImage(
        tempCanvas,
        startX, startY, minSide, minSide,
        0,0, MODEL_INPUT_SIZE, MODEL_INPUT_SIZE
    )

    const previewUrl = resizedCanvas.toDataURL('image/jpeg', 0.9) //Per mostrar imatge retallada a l'usuari

    const resizedData = ctx.getImageData(0,0, MODEL_INPUT_SIZE, MODEL_INPUT_SIZE).data

    //Convertim els pixels RGBA a RGB normalitzats
    const pixelCount = MODEL_INPUT_SIZE * MODEL_INPUT_SIZE
    const floatData = new Float32Array(pixelCount * 3)
    for(let i = 0; i < pixelCount; i++){
        floatData[i] = resizedData[i*4]/255.0
        floatData[pixelCount + i]=resizedData[i*4+1]/255.0
        floatData[2*pixelCount+i]=resizedData[i*4+2]/255.0

    }
    //const inputTensor = new ort.Tensor('float32', floatData, [1,3,MODEL_INPUT_SIZE, MODEL_INPUT_SIZE])

    if (!ortRuntime) {
    throw new Error('ONNX Runtime no està inicialitzat')
    }
//Utilitzem el runtime d'ONNX carregat (webgpu o wasm)
    const inputTensor = new ortRuntime.Tensor( 
        'float32',
        floatData,
        [1, 3, MODEL_INPUT_SIZE, MODEL_INPUT_SIZE]
    )

    //Executem la predicció amb el model YOLO passat a onnx
    const inptName = inferenceSession.inputNames[0]
    const results = await inferenceSession.run({[inptName]: inputTensor})
    const outputName = inferenceSession.outputNames[0]
    //const logits = results[outputName].data as Float32Array
    //const probabilities = softmax(logits)

    //PROVAAA
    const rawOutput = results[outputName].data as Float32Array
    const sum = rawOutput.reduce((acc, v) => acc + v, 0)
    const isAlreadyProbabilities =
      rawOutput.every((v) => v >= 0 && v <= 1) && Math.abs(sum - 1.0) < 0.05

    const probabilities = isAlreadyProbabilities
      ? Array.from(rawOutput)
      : softmax(rawOutput)

    //Busquem quina classe té la probabilitat més alta
    let maxIdx = 0
    for(let i = 1; i< probabilities.length; i++){
        if (probabilities[i] > probabilities[maxIdx]){
            maxIdx = i
        }
    }
    return {
        category: CLASSES[maxIdx],
        confidence: Number(probabilities[maxIdx].toFixed(4)),
        previewUrl, //Per mostrar imatge a l'usuari
    }
}

