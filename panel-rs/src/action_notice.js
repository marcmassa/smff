  const notices = notice(view);
  if (data?.actions_why) {
    const message = LANGUAGE === 'es' ? 'Podrían faltar acciones en curso.' : 'Some running actions may be missing.';
    notices.push(el('div.notice', { role: 'status' }, icon('warn'), el('p', message, ' (', data.actions_why, ')')));
  }
  renew(at('notice'), notices);
