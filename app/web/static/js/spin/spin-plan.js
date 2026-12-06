// What a spin response means for the animation: the titles to draw, their
// weights and posters, and which of them the animation has to land on.
// Pure — no DOM — so it can be checked on its own.

export function spinPlan(data) {
  const hasPool = !!(data.wheel_pool && data.wheel_pool.length >= 2);
  // No usable pool (a single-title list): two copies of the title still make
  // something to spin.
  const pool = hasPool ? data.wheel_pool : [data.original_title, data.original_title];
  // The movies and random roulettes send the winner's segment explicitly: a
  // Marvel/DC lot is drawn as "Marvel"/"DC" while the card is for the first
  // title of that list, so the card's title can't be looked up in the pool.
  let winnerIndex = (hasPool && Number.isInteger(data.wheel_winner_index))
    ? data.wheel_winner_index
    : pool.indexOf(data.original_title);
  if (winnerIndex === -1) winnerIndex = 0;
  return {
    pool,
    weights: hasPool ? data.wheel_weights : undefined,
    posters: hasPool ? data.wheel_posters : undefined,
    winnerIndex,
  };
}
