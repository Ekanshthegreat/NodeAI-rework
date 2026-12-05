// Deploy the successful GitHub Pages build into the existing Bolt project.
// Run from the Bolt project root; no credentials or third-party packages are used.
import { createHash } from 'node:crypto';
import { mkdir, mkdtemp, readFile, rename, rm, writeFile } from 'node:fs/promises';
import { dirname, join, resolve } from 'node:path';

const source = new URL(process.argv[2] || 'https://ekanshthegreat.github.io/NodeAI-rework/');
if (!source.pathname.endsWith('/')) throw new Error('The build URL must end in a slash');
if (source.protocol !== 'https:' && !['127.0.0.1', 'localhost'].includes(source.hostname))
  throw new Error('A remote build must use HTTPS');
const response = await fetch(new URL('site-files.json', source), {
  cache: 'no-store',
  signal: AbortSignal.timeout(30000),
});
if (!response.ok) throw new Error(`Build manifest returned ${response.status}`);
const manifest = await response.json();
if (
  manifest.version !== 1 ||
  !Array.isArray(manifest.files) ||
  !manifest.files.length ||
  !/^[a-f0-9]{40}$/.test(manifest.revision) ||
  typeof manifest.base !== 'string' ||
  !/^\/[a-zA-Z0-9_/-]*\/$|^\/$/.test(manifest.base)
)
  throw new Error('Unsupported build manifest');
const paths = new Set();
for (const file of manifest.files) {
  if (
    typeof file.path !== 'string' ||
    !/^[A-Za-z0-9._/ -]+$/.test(file.path) ||
    file.path.startsWith('/') ||
    file.path.includes('\\') ||
    file.path.split('/').some((part) => !part || part === '.' || part === '..') ||
    paths.has(file.path) ||
    !/^[a-f0-9]{64}$/.test(file.sha256) ||
    !Number.isSafeInteger(file.bytes) ||
    file.bytes < 0
  )
    throw new Error('Invalid build file entry');
  paths.add(file.path);
}
if (!paths.has('index.html')) throw new Error('The build is missing its entry page');
const output = resolve('dist');
const stage = await mkdtemp(join(dirname(output), '.nodeai-build-'));
const backup = `${stage}-previous`;
let next = 0;
try {
  const transfers = await Promise.allSettled(
    Array.from({ length: 4 }, async () => {
      while (next < manifest.files.length) {
        const file = manifest.files[next++];
        const url = new URL(file.path, source);
        url.searchParams.set('release', manifest.revision);
        const download = await fetch(url, {
          signal: AbortSignal.timeout(30000),
          redirect: 'error',
        });
        if (!download.ok) throw new Error(`${file.path} returned ${download.status}`);
        let bytes = Buffer.from(await download.arrayBuffer());
        if (
          bytes.length !== file.bytes ||
          createHash('sha256').update(bytes).digest('hex') !== file.sha256
        )
          throw new Error(`Build verification failed for ${file.path}`);
        // Rewrite only root-relative URL literals. GitHub source links stay intact.
        if (manifest.base !== '/' && /\.(?:html|js|css)$/.test(file.path)) {
          const escaped = manifest.base.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
          const pattern = new RegExp('(["\'`(])' + escaped, 'g');
          bytes = Buffer.from(bytes.toString('utf8').replace(pattern, '$1/'));
        }
        const destination = join(stage, file.path);
        await mkdir(dirname(destination), { recursive: true });
        await writeFile(destination, bytes);
      }
    })
  );
  const failed = transfers.find((transfer) => transfer.status === 'rejected');
  if (failed) throw failed.reason;
  await writeFile(
    join(stage, 'deployment.json'),
    JSON.stringify({ source: source.href, revision: manifest.revision }, null, 2)
  );
  const entry = await readFile(join(stage, 'index.html'), 'utf8');
  if (!entry.includes('<html')) throw new Error('The downloaded entry page is not HTML');
  let previous = false;
  try {
    await rename(output, backup);
    previous = true;
  } catch (error) {
    if (error.code !== 'ENOENT') throw error;
  }
  try {
    await rename(stage, output);
  } catch (error) {
    if (previous) await rename(backup, output);
    throw error;
  }
  if (previous) await rm(backup, { recursive: true, force: true });
  console.log(
    `NodeAI ${manifest.revision}: verified ${manifest.files.length} files for nodeai.vip`
  );
} finally {
  await rm(stage, { recursive: true, force: true });
}
