# -*- coding: utf-8 -*-
"""无 QRhi 设备时的深度参考。使用实际 DPR 和步长进行逐像素射线积分。"""

import numpy as np

from ..intensity import image_of
from .raycast import integrate


def _rasterize(projection, batch, zbuf, image, dpr):
    points = projection.project(batch.vertices)
    box = projection.plot
    height,width = zbuf.shape
    xy = (points[:,:,:2]-[box.left(),box.top()])*dpr-.5
    widths = np.broadcast_to(batch.width,(len(xy),))
    for index, vertices in enumerate(xy):
        if not np.isfinite(vertices).all():
            continue
        rad = 0 if len(vertices)==3 else widths[index]*dpr*.5
        left,top = np.maximum(0,np.ceil(vertices.min(axis=0)-rad)).astype(np.intp)
        right,bottom = np.minimum([width,height],np.floor(vertices.max(axis=0)+rad)+1).astype(np.intp)
        if right<=left or bottom<=top:
            continue
        region = np.s_[top:bottom,left:right]
        y,x = np.ogrid[top:bottom,left:right]
        a = vertices[0]
        if len(vertices)==1:
            symbol = batch.meta.get("symbol")
            if symbol=="square":
                valid = np.maximum(abs(x-a[0]),abs(y-a[1])) <= rad
            elif symbol=="diamond":
                valid = abs(x-a[0])+abs(y-a[1]) <= rad
            else:
                valid = (x-a[0])**2+(y-a[1])**2 <= rad**2
            weights = np.ones((*valid.shape,1))
        elif len(vertices)==2:
            u = vertices[1]-a
            t = np.clip(((x-a[0])*u[0]+(y-a[1])*u[1])/max(1.e-12,np.dot(u,u)),0,1)
            valid = (x-a[0]-t*u[0])**2+(y-a[1]-t*u[1])**2 <= rad**2
            if batch.meta.get("pattern") in ("dashed","dotted"):
                dash = rad*(8 if batch.meta["pattern"] == "dashed" else 2)
                valid &= (t*np.linalg.norm(u))%max(.001,dash+rad*4)<=dash
            weights = np.stack((1.-t,t),axis=-1)
        else:
            u,v = vertices[1:]-a
            area = u[0]*v[1]-u[1]*v[0]
            if abs(area)<1.e-11:
                continue
            b = ((x-a[0])*v[1]-(y-a[1])*v[0])/area
            c = (u[0]*(y-a[1])-u[1]*(x-a[0]))/area
            valid = (b>=-1.e-9) & (c>=-1.e-9) & (b+c<=1.+1.e-9)
            weights = np.stack((1.-b-c,b,c),axis=-1)
        depth = points[index,:,2]
        weights = weights/(1.-projection.p*depth)
        weights /= weights.sum(axis=-1,keepdims=True)
        z = weights @ depth
        valid &= z>=zbuf[region]
        if not valid.any():
            continue
        section = batch.meta.get("slice")
        if section is not None:
            world = weights[valid] @ batch.vertices[index]
            value = section.volume.sample(section.volume.index(world),method=section.method)
            rgba = section.scale.rgba(value,np.isfinite(value))/255.
        elif batch.colors.ndim == 3:
            rgba = weights[valid] @ batch.colors[index]
        else:
            rgba = np.broadcast_to(batch.colors[index],(int(valid.sum()),4))
        alpha = rgba[:,3:]
        rgb = image[region][valid]
        image[region][valid] = np.column_stack((rgba[:,:3]*alpha,alpha))+(1.-alpha)*rgb
        zbuf[region][valid] = np.where(alpha[:,0]>=.9999,z[valid],zbuf[region][valid])


def reference_volume(painter, projection, batches, rays):
    box = projection.plot
    dpr = painter.device().devicePixelRatioF()
    w,h = int(np.ceil(box.width()*dpr)),int(np.ceil(box.height()*dpr))
    zbuf = np.full((h,w),-projection.span)
    image = np.zeros((h,w,4))
    for _,batch in batches:
        _rasterize(projection,batch,zbuf,image,dpr)
    near = min(projection.span,.75/projection.p) if projection.p else projection.span
    ordered = sorted(rays,key=lambda r:projection.project(r.volume.bounds.mean(axis=0))[2])
    for start in range(0,h,48):
        region = np.s_[start:start+48]
        yy,xx = np.ogrid[start:min(h,start+48),:w]
        x = box.left()+(xx+.5)/dpr
        y = box.top()+(yy+.5)/dpr
        origin = projection.unproject(x,y,near)
        axis = projection.unproject(x,y,zbuf[region])-origin
        limit = np.linalg.norm(axis,axis=-1)
        axis /= np.maximum(limit,1.e-15)[...,None]
        for current in ordered:
            rgba = integrate(current,origin,axis,limit)
            image[region] = rgba+(1.-rgba[...,3:])*image[region]
    image[...,:3] /= np.where(image[...,3:]==0,1.,image[...,3:])
    painter.drawImage(box,image_of(np.rint(255*np.clip(image,0.,1.)).astype(np.uint8)))
