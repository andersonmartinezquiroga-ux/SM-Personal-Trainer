const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict'),path=require('node:path');
const code=fs.readFileSync(path.join(__dirname,'../src/solve.js'),'utf8'),cases=JSON.parse(fs.readFileSync(path.join(__dirname,'cases.json'),'utf8'));
for(const [i,c] of cases.entries()){const actual=JSON.parse(vm.runInNewContext(code+'\nJSON.stringify(solve('+JSON.stringify(c.input)+'))',{}, {timeout:1000}));assert.deepEqual(actual,c.expected,'case '+i);}
console.log(cases.length+'/'+cases.length+' casos aprobados: normales, vacío, decimales, claves especiales, desbordamiento, registros inválidos');
