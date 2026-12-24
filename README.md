<p>
<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/header-dark.svg">
  <img src="assets/header-light.svg" alt="Kenneth Park" width="100%" align="top">
</picture>
</p>

I'm a CS student at Rutgers with a Data Science minor, graduating in January 2027. In summer 2026 I was a full-stack developer for the Data Informatics Group at Rutgers CUPR, working on a Census data platform in FastAPI, PostgreSQL and React.

Right now most of my time goes into Lanewise and a couple of Roblox games that are private until they're playable.

[Website and resume](https://aye-shun.github.io/kenneth-park-portfolio/) · [LinkedIn](https://www.linkedin.com/in/kennethpark14)

### [Lanewise](https://github.com/Aye-Shun/lanewise)

<p>
<a href="https://github.com/Aye-Shun/lanewise">
<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/lanewise-dark.png">
  <img src="assets/lanewise-light.png" alt="Two parts of Lanewise with sample data: the Ahri against Yasuo lane matchup shown in champion select, and the in-game overlay with enemy spell timers, CS per minute and objective timers" width="100%" align="top">
</picture>
</a>
</p>

A macOS app for League of Legends, written in Swift and SwiftUI. When you lock in a champion it sets up your runes, items and summoner spells. In game, an overlay shows enemy spell timers, CS per minute and objectives. It reads the game only through Riot's local APIs, so there's no memory reading or code injection. The [latest release](https://github.com/Aye-Shun/lanewise/releases/latest) runs on macOS 14 or later.

### [Second Opinion](https://github.com/Aye-Shun/second-opinion)

A command-line tool that has Claude, Gemini and GPT review the same code change, then check each other's findings. I picked the project and approved the design. The models wrote the code, and the commits credit the one that wrote each part.

In the benchmark every model caught all nine planted bugs alone. GPT also found two real problems the other two missed, and both agreed once they saw them. You can [step through the runs](https://aye-shun.github.io/second-opinion/).

### Smaller projects

- [Pathfinder Lab](https://github.com/Aye-Shun/pathfinder-lab): paint walls and rough terrain on a grid and compare the routes BFS and Dijkstra pick. The line around my name up top is a BFS route.
- [Bookmark API](https://github.com/Aye-Shun/bookmark-api): save links and filter them by tag. FastAPI and SQLite, with tests.
- [Game Boy CPU](https://github.com/Aye-Shun/gameboy-cpu): an emulator I started in 2025 and haven't gotten far with. A handful of opcodes work.

<p>
<picture>
  <source media="(prefers-color-scheme: dark)" srcset="stats-dark.svg">
  <img src="stats.svg" alt="My GitHub contributions in the last year, pull requests and public repos" width="500" align="top">
</picture>
</p>
