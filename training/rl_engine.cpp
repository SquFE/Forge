// Batched self-play driver. Build with C++17 and run through rl.py.
#define main submission_main
#include "../submission/baselineV3.cpp"
#undef main
#include <fstream>
#include <iomanip>
#include <iostream>

bool won(int p,int side)
{
	for(auto [id,k]:belong[p])
	{
		int mask=lines[id].mask[side];
		if(mask&(mask>>1)&(mask>>2)&(mask>>3)&(mask>>4)) return true;
	}
	return false;
}

int main(int argc,char **argv)
{
	if(argc!=4 && (argc!=9 || std::string(argv[4])!="--match")) return 2;
	// Slots 0/1 hold the current black/white models; 2/3 hold the reference.
	Net weights[4];
	static_assert(sizeof(Net)==(30*32+32+32*16+16+16+1)*sizeof(float),"unexpected weight layout");
	std::ifstream input(argv[1],std::ios::binary);
	if(!input.read(reinterpret_cast<char *>(weights),sizeof(weights))) return 2;
	float discount[M+6],gamma=std::stof(argv[2]);
	int depth=std::stoi(argv[3]);
	discount[0]=1;
	for(int i=1; i<M+6; i++) discount[i]=discount[i-1]*gamma;
	init();
	deadline=Clock::time_point::max();
	std::cout<<std::setprecision(9);

	if(argc==9)
	{
		std::string cmd;
		while(std::cin>>cmd)
		{
			if(cmd=="START")
			{
				if(!(std::cin>>me) || (me!=1 && me!=2)) return 3;
				start_game();
				for(int i=0; i<4; i++)
				{
					int p=std::stoi(argv[5+i]);
					if(p<0 || p>=M || board[p]) return 3;
					change(p,1+i%2,1);
				}
				std::cout<<"OK"<<std::endl;
			}
			else if(cmd=="TURN")
			{
				int p=-1;
				dfs(me,depth,0,-INF,INF,p,weights[me-1]);
				if(p<0 || board[p]) return 3;
				change(p,me,1);
				std::cout<<p/N<<' '<<p%N<<std::endl;
			}
			else if(cmd=="PLACE")
			{
				int r,c;
				if(!(std::cin>>r>>c) || !inside(r,c) || board[r*N+c]) return 3;
				change(r*N+c,3-me,1);
			}
			else if(cmd=="END") break;
			else return 3;
		}
		return 0;
	}
	int black,white,labels;
	while(std::cin>>black>>white>>labels)
	{
		start_game();
		for(int i=0; i<4; i++)
		{
			int p;
			if(!(std::cin>>p) || p<0 || p>=M || board[p]) return 3;
			change(p,1+i%2,1);
		}
		for(int ply=0; ; ply++)
		{
			int s=1+ply%2,slot=s==1? black:white,p=-1;
			float y[2]{};
			// Both learners and the arena play with the deployment search.
			dfs(s,depth,0,-INF,INF,p,weights[slot]);
			if(p<0 || board[p]) return 3;
			if(labels)
			{
				float x[30];
				features(s,x);
				if(labels==2)
					for(int j=0; j<2; j++)
					{
						int best=-1;
						y[j]=dfs(s,depth,0,-INF,INF,best,weights[j],discount);
					}
				std::cout<<p<<' '<<y[0]<<' '<<y[1];
				for(float v:x) std::cout<<' '<<v;
				std::cout<<'\n';
			}
			change(p,s,1);
			int winner=won(p,s)? s:0;
			if(winner || stones[1]+stones[2]==M)
			{
				std::cout<<"end "<<winner<<'\n';
				break;
			}
		}
	}
}
