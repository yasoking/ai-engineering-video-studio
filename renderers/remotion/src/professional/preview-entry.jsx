import React from 'react';
import {registerRoot,Composition} from 'remotion';
import {DesignPreview} from './DesignPreview';
const Root=()=> <Composition id="ProfessionalPreview" component={DesignPreview} width={1920} height={1080} fps={30} durationInFrames={180} defaultProps={{language:'en'}}/>;
registerRoot(Root);