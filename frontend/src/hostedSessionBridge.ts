import type {DemoSession} from './session.ts';
type User={getIdToken():Promise<string>};
/** Guard the async IdP token acquisition BEFORE starting a backend login. */
export class HostedSessionBridge {
 private epoch=0;
 get version(){return this.epoch;}
 constructor(private session:Pick<DemoSession,'clear'|'login'>){}
 clear(){this.epoch++;this.session.clear();}
 async update(user:User|null,base:string):Promise<'active'|'cleared'|'stale'> {
  const generation=++this.epoch;this.session.clear();
  if(!user)return 'cleared';
  try{
   const token=await user.getIdToken();
   if(generation!==this.epoch)return 'stale';
   await this.session.login(token,base);
   return generation===this.epoch?'active':'stale';
  }catch{
   if(generation!==this.epoch)return 'stale';
   this.session.clear();throw Error('Preview identity unavailable.');
  }
 }
}
