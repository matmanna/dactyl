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

export function getMDXComponents(components?: MDXComponents) {
  return {
    ...defaultMdxComponents,
    ResumeDiagram,
    Keys,
    Hero,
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
