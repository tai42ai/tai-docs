import path from 'node:path';

import lint from '@tai42/lint/eslint';

export default lint(path.resolve(import.meta.dirname, '../..'));
