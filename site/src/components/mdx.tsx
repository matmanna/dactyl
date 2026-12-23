import defaultMdxComponents from 'fumadocs-ui/mdx';
import type { MDXComponents } from 'mdx/types';
import { ArchitectureDiagram, Key, ResumeDiagram, SetupsDiagram, SurvivalDiagram } from './diagrams';
import { Hero, S, Unverified } from './bits';
import { InstallBlock } from './install-block';
import { Looks } from './looks';

export function getMDXComponents(components?: MDXComponents) {
  return {
    ...defaultMdxComponents,
    ArchitectureDiagram,
    SurvivalDiagram,
    SetupsDiagram,
    ResumeDiagram,
    Key,
    Hero,
    S,
    Unverified,
    InstallBlock,
    Looks,
    ...components,
  } satisfies MDXComponents;
}

export const useMDXComponents = getMDXComponents;

declare global {
  type MDXProvidedComponents = ReturnType<typeof getMDXComponents>;
}
