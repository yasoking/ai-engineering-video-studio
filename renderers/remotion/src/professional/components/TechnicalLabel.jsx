import React from 'react';
import {useCurrentFrame,interpolate} from 'remotion';
import {getFontFamily,getTextDirection} from '../theme';
export const TechnicalLabel = ({text,x,y,color='#F1F5F9',start=0,language='en'}) => {const f=useCurrentFrame();const opacity=interpolate(f,[start,start+12],[0,1],{extrapolateLeft:'clamp',extrapolateRight:'clamp'});return <div dir={getTextDirection(language)} style={{position:'absolute',left:x,top:y,opacity,color,fontFamily:getFontFamily(language),fontSize:36,fontWeight:700,textShadow:`0 0 18px ${color}55`}}>{text}</div>};