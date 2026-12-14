// Visit the wiki for more info - https://kubejs.com/
console.info('Hello, World! (Loaded server example script)')

ServerEvents.recipes(event => {
  const regexBans = [
    /create_sa:.*jetpack/,
    /create_sa:.*thrower/,
    /cgs:.*gatling.*/,
    /cgs:.*grenade.*/,
    /cgs:.*rocket.*/,
    /cgs:.*reflex.*/,
    /cgs:.*holo.*/,
    /cgs:.*laser.*/
  ]

  const exactBans = [
    'create_sa:flamethrower', // Огнемёт из Create Stuff 'N Additions
    'cgs:blazegun',           // Всполохомёт
    'cgs:launcher',           // Ракетница
    'cgs:nailgun',
    'cgs:shockgun',
    'cgs:railgun'
  ]

  regexBans.forEach(pattern => event.remove({ output: pattern }))
  exactBans.forEach(id => {
    if (Item.exists(id)) {
      event.remove({ output: id })
    }
  })
})