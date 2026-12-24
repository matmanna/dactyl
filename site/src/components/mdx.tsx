import { Accordion } from 'fumadocs-ui/components/accordion';
import { Tab, Tabs } from 'fumadocs-ui/components/tabs';
import defaultMdxComponents from 'fumadocs-ui/mdx';
import type { MDXComponents } from 'mdx/types';
import { ArchitectureDiagram, Key, ResumeDiagram, SetupsDiagram, SurvivalDiagram } from './diagrams';
import { Hero, S, Unverified } from './bits';
import { Faq } from './faq';
import { InstallBlock } from './install-block';
import { Keys } from './keys';
import { Looks } from './looks';

export function getMDXComponents(components?: MDXComponents) {
  return {
    ...defaultMdxComponents,
    ArchitectureDiagram,
    SurvivalDiagram,
    SetupsDiagram,
    ResumeDiagram,
    Key,
    Keys,
    Hero,
    S,
    Unverified,
    InstallBlock,
    Looks,
    Accordion,
    Accordions: Faq,
    Tab,
    Tabs,
    ...components,
  } satisfies MDXComponents;
}

export const useMDXComponents = getMDXComponents;

declare global {
  type MDXProvidedComponents = ReturnType<typeof getMDXComponents>;
}
