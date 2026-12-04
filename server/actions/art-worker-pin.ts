import type {GameArtWorkerPin} from '../pipeline/types';

/** Check the actual checked-out source and reviewed capture image before provider credentials are read. */
export function requireArtWorkerPin(pin:GameArtWorkerPin|undefined,env:NodeJS.ProcessEnv){
 if(!pin||!pin.sourceSha||pin.sourceSha!==env.FACTORY_REVIEWED_SOURCE_SHA||
    !pin.workerSha||pin.workerSha!==env.GITHUB_SHA||
    !pin.sandboxImage||pin.sandboxImage!==env.FACTORY_SANDBOX_IMAGE||
    pin.sandboxSourceSha!==undefined&&(!/^[a-f0-9]{40}$/.test(pin.sandboxSourceSha)||pin.sandboxSourceSha!==env.FACTORY_DEV_SANDBOX_SOURCE_SHA))throw Error('ART_WORKER_PIN_REQUIRED');
}
