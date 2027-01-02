import { Accordion } from 'fumadocs-ui/components/accordion';
import defaultMdxComponents from 'fumadocs-ui/mdx';
import type { MDXComponents } from 'mdx/types';
import { ResumeDiagram } from './diagrams';
import { Hero, Released, S } from './bits';
import { Clip } from './clip';
import { Faq } from './faq';
import { InstallBlock } from './install-block';
import { Keys } from './keys';
import { Looks } from './looks';
import { t } from '@/lib/i18n';

export function getMDXComponents(components?: MDXComponents, lang = 'en') {
  return {
    ...defaultMdxComponents,
    ResumeDiagram,
    Keys,
    Hero: () => <Hero tagline={t(lang, 'hero.tagline')} />,
    S,
    Released,
    Clip,
    InstallBlock,
    Looks,
    Accordion,
    Accordions: Faq,
    ...components,
  } satisfies MDXComponents;
}

declare global {
  type MDXProvidedComponents = ReturnType<typeof getMDXComponents>;
}
