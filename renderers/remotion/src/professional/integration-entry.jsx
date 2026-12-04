import React from 'react';
import {Composition, registerRoot} from 'remotion';
import {IntegrationScene} from './IntegrationScene';
const Root = () => <Composition id="IntegrationBenchmark" component={IntegrationScene} durationInFrames={402} fps={30} width={1920} height={1080}/>;
registerRoot(Root);