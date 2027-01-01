import {usePluginData} from '@docusaurus/useGlobalData';

import type {Card} from './PostCard';

/** Every post, newest first. */
export const usePosts = (): Card[] => (usePluginData('blog-posts') as {posts: Card[]}).posts;
