    const said = await answer.json().catch(() => null);
    if (!answer.ok && said?.why === 'cli' && said.excluded) {
      return { why: say('act.why.excluded', { folder: said.excluded }) };
    }
