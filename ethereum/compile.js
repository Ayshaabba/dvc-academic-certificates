// Compiles AcademicCertificates.sol and writes web/contract.js for the website.
// Usage: npm install solc@0.8.30 && node ethereum/compile.js
const fs = require('fs'), path = require('path'), solc = require('solc');
const name = 'AcademicCertificates';
const source = fs.readFileSync(path.join(__dirname, name + '.sol'), 'utf8').replace(/\r\n/g, '\n');
const out = JSON.parse(solc.compile(JSON.stringify({
  language: 'Solidity', sources: { [name + '.sol']: { content: source } },
  settings: { optimizer: { enabled: true, runs: 200 }, evmVersion: 'paris',
    outputSelection: { '*': { '*': ['evm.bytecode.object'] } } } })));
if (out.errors) { console.error(out.errors.map(e => e.formattedMessage).join('\n')); process.exit(1); }
const contract = { name, compiler: solc.version(), source, bytecode: '0x' + out.contracts[name + '.sol'][name].evm.bytecode.object };
fs.writeFileSync(path.join(__dirname, '..', 'web', 'contract.js'),
  '// Made by ethereum/compile.js. Do not edit: change the .sol file and compile again.\nconst CONTRACT = ' + JSON.stringify(contract, null, 1) + ';\n');
console.log('compiled', name, 'with', contract.compiler, '-', contract.bytecode.length / 2 - 1, 'bytes');
