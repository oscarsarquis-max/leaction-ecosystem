'use strict';

const { test } = require('node:test');
const assert = require('node:assert/strict');
const fs = require('fs');
const path = require('path');

test('cancelamento de cobrança só chama o Mercado Pago se o pagamento estiver pending', () => {
  const source = fs.readFileSync(path.join(__dirname, 'amount-checkout.js'), 'utf8');
  assert.match(source, /currentStatus === 'pending' \|\| currentStatus === 'in_process'/);
  assert.match(source, /payload.cancelled \|\| String\(row.status \|\| ''\).toUpperCase\(\) === 'CANCELLED'/);
  assert.match(source, /authenticateAmountApp/);
});
