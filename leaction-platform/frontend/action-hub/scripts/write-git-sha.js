'use strict';

const { execSync } = require('child_process');
const fs = require('fs');
const path = require('path');

function readSha() {
  for (const key of ['GIT_SHA', 'SOURCE_COMMIT', 'GITHUB_SHA', 'COMMIT_SHA']) {
    const val = String(process.env[key] || '').trim();
    if (val) return val.slice(0, 12);
  }
  const roots = [
    path.join(__dirname, '..'),
    path.join(__dirname, '..', '..', '..'),
  ];
  for (const root of roots) {
    try {
      const fromFile = fs.readFileSync(path.join(root, 'GIT_SHA'), 'utf8').trim();
      if (fromFile) return fromFile.slice(0, 12);
    } catch {
      /* next */
    }
  }
  try {
    return execSync('git rev-parse --short=12 HEAD', {
      cwd: path.join(__dirname, '..'),
      encoding: 'utf8',
      stdio: ['ignore', 'pipe', 'ignore'],
    }).trim();
  } catch {
    return '';
  }
}

const sha = readSha();
if (!sha) {
  console.error('write-git-sha: não foi possível resolver o SHA do commit');
  process.exit(1);
}

const dest = path.join(__dirname, '..', 'GIT_SHA');
fs.writeFileSync(dest, `${sha}\n`, 'utf8');
process.env.GIT_SHA = sha;
console.log(`write-git-sha: ${sha}`);
