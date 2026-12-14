// Visit the wiki for more info - https://kubejs.com/
console.info('Hello, World! (Loaded client example script)')

RecipeViewerEvents.removeEntries('item', event => {
  const regexHide = [
    /create_sa:.*jetpack/,
    /create_sa:.*thrower/,
    /cgs:.*gatling.*/,
    /cgs:.*grenade.*/,
    /cgs:.*rocket.*/,
    /cgs:.*reflex.*/,
    /cgs:.*holo.*/,
    /cgs:.*laser.*/
  ]

  const exactHide = [
    'create_sa:flamethrower',
    'cgs:blazegun',
    'cgs:launcher',
    'cgs:nailgun',
    'cgs:shockgun',
    'cgs:railgun'
  ]

  regexHide.forEach(pattern => event.remove(pattern))
  exactHide.forEach(id => {
    if (Item.exists(id)) {
      event.remove(id)
    }
  })
})
