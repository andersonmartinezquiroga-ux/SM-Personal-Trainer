function solve(input) {
  if (!Array.isArray(input)) {
    return { validas: 0, invalidas: 0, volumen: 0, porGrupo: {} };
  }

  let validas = 0;
  let invalidas = 0;
  let volumenTotal = 0;
  const porGrupo = Object.create(null);

  for (let i = 0; i < input.length; i++) {
    const reg = input[i];

    if (
      !reg ||
      typeof reg !== 'object' ||
      typeof reg.grupo !== 'string' ||
      reg.grupo.trim() === '' ||
      typeof reg.series !== 'number' ||
      !Number.isInteger(reg.series) ||
      reg.series <= 0 ||
      !Number.isFinite(reg.series) ||
      typeof reg.repeticiones !== 'number' ||
      !Number.isInteger(reg.repeticiones) ||
      reg.repeticiones <= 0 ||
      !Number.isFinite(reg.repeticiones) ||
      typeof reg.kg !== 'number' ||
      reg.kg <= 0 ||
      !Number.isFinite(reg.kg)
    ) {
      invalidas++;
      continue;
    }

    const grupo = reg.grupo;
    const volumenReg = reg.series * reg.repeticiones * reg.kg;
    if (!Number.isFinite(volumenReg) || !Number.isFinite(volumenTotal + volumenReg) || !Number.isFinite((porGrupo[grupo] || 0) + volumenReg)) { invalidas++; continue; }
    validas++;
    volumenTotal += volumenReg;

    if (porGrupo[grupo] === undefined) {
      porGrupo[grupo] = 0;
    }
    porGrupo[grupo] += volumenReg;
  }

  return {
    validas: validas,
    invalidas: invalidas,
    volumen: volumenTotal,
    porGrupo: porGrupo
  };
}
