import React from 'react';
import {AbsoluteFill, Audio, Freeze, Sequence, staticFile, useCurrentFrame, interpolate} from 'remotion';
import {AssetLayer} from './components/AssetLayer';

export const IntegrationScene = () => {
  const frame = useCurrentFrame();
  const opacity = interpolate(frame,[0,15],[0,1],{extrapolateRight:'clamp'});
  return <AbsoluteFill style={{background:'radial-gradient(ellipse at 25% 40%, #172d40, #06090e 75%)',color:'#f1f5f9',fontFamily:'Noto Sans, sans-serif'}}>
    <div style={{position:'absolute',left:90,top:60,opacity}}>
      <div style={{color:'#00D9FF',fontSize:24,letterSpacing:5}}>AERODYNAMICS / 02</div>
      <div style={{fontSize:54,fontWeight:700,marginTop:12}}>Understanding wing lift</div>
    </div>
    <div style={{position:'absolute',left:90,top:210,fontSize:24,color:'#94a3b8'}}>WING STRUCTURE</div>
    <div style={{position:'absolute',left:1080,top:210,fontSize:24,color:'#94a3b8'}}>LIFT EQUATION</div>
    <Freeze frame={Math.min(frame,359)}>
      <AssetLayer src="integration/wing.mp4" x={90} y={260} width={940} height={529} durationInFrames={360} playbackRate={0.5} fadeInFrames={12} fadeOutFrames={0}/>
    </Freeze>
    <Freeze frame={Math.min(frame,400)}>
      <AssetLayer src="integration/equation.mp4" x={1080} y={260} width={750} height={422} durationInFrames={401} fadeInFrames={12} fadeOutFrames={0}/>
    </Freeze>
    <div style={{position:'absolute',left:1050,top:250,height:540,width:1,background:'#34485a'}}/>
    <div style={{position:'absolute',left:90,right:90,bottom:80,borderTop:'1px solid #34485a',paddingTop:30,textAlign:'center'}}>
      <div style={{fontSize:34,fontWeight:700,color:'#00D9FF'}}>Lift depends on airspeed, density, wing area and lift coefficient</div>
      <div style={{fontSize:24,marginTop:12,color:'#aab9ca'}}>Educational schematic - not a structural or CFD simulation</div>
    </div>
    <Audio src={staticFile('integration/narration.mp3')}/>
  </AbsoluteFill>;
};