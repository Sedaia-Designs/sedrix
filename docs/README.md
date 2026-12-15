# Sedrix documentation

The user documentation for Sedrix, written as Markdown pages for the Sedaia Docs site
(Astro Starlight, `apps/docs` in the `sedaia-web-platform` repository). This file is not part of
the site.

`sedrix/` mirrors the site's product layout and is copied as a whole to
`apps/docs/src/content/docs/sedrix/`:

```text
sedrix/
├── index.md                    # product overview (/sedrix/)
├── historical/                 # releases without their own doc set
│   ├── index.md
│   └── changelogs/0.1.0.md
└── versions/0.2.0/             # one doc set per release
    ├── index.md
    ├── getting-started.md
    ├── changelog.md
    ├── guides/
    └── reference/
```

## Publish to the docs site

1. Copy `docs/sedrix/` into the site's `apps/docs/src/content/docs/sedrix/`, replacing any
   earlier copy so pages removed here are removed there too.

   In the copy, convert the relative file links between pages to absolute site paths with a
   trailing slash: `guides/releases.md#publish` in `versions/0.2.0/index.md` becomes
   `/sedrix/versions/0.2.0/guides/releases/#publish`, and a link to an `index.md` becomes its
   folder's path, such as `/sedrix/versions/0.2.0/`.

2. The first time only, register the product in `apps/docs/src/lib/products.ts`:

   ```ts
   {
       id: 'sedrix',
       label: 'Sedrix',
       shortName: 'Sedrix',
       versions: [{ id: '0.2.0', label: '0.2.0', status: 'current' }],
   },
   ```

3. The first time only, add its sidebar group to `apps/docs/astro.config.mjs`, before
   `apiReferenceSidebarGroup`. The group's `label` must match `products.ts`:

   ```js
   {
       label: 'Sedrix',
       items: [
           { slug: 'sedrix' },
           ...versionSidebarGroups('sedrix'),
           {
               label: 'Historical documentation',
               collapsed: true,
               items: [
                   { slug: 'sedrix/historical' },
                   {
                       label: 'Changelogs',
                       collapsed: true,
                       items: [
                           { autogenerate: { directory: 'sedrix/historical/changelogs' } },
                       ],
                   },
               ],
           },
       ],
   },
   ```

4. Optionally, list it on the home page in `apps/docs/src/components/ProjectFinder.svelte`.
5. Update the scope in `apps/docs/CLAUDE.md` and `AGENTS.md`, which list the documented products,
   and check the site with `npx nx run @sedaia/docs:build` and `typecheck`.

## Add a release

Copy `versions/<previous>/` to `versions/<new>/`, update its pages and its `changelog.md`, and
point the links in `sedrix/index.md` and `historical/index.md` at the new version. In `products.ts`, add the
new version first with status `current` and change the previous one to `previous`.

## Conventions

- Starlight Markdown: every page has a `title` and a `description`; `sidebar.order` sets the
  order within a folder.
- Links between pages are relative file links, such as `../guides/releases.md#publish`, so the
  pages can be read in the repository. They are converted to site paths when published.
- Document only what the release does; check facts against the code and the tests.
