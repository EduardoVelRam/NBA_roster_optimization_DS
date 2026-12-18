import argparse
from .config import current_season


def main():
    p=argparse.ArgumentParser(description='NBA Roster Optimization')
    sub=p.add_subparsers(dest='command',required=True)
    r=sub.add_parser('refresh');r.add_argument('--season',type=int,default=current_season());r.add_argument('--input-dir',default='data/input');r.add_argument('--offline-tables',action='store_true',help='Do not request Basketball Reference HTML; use local tables only')
    r.add_argument('--lineups',action='store_true',help='Request observed five-player lineup statistics from NBA Stats')
    l=sub.add_parser('snapshots');l.add_argument('--season',type=int,default=current_season())
    sub.add_parser('init-db')
    args=p.parse_args()
    if args.command=='refresh':
        from .acquire import acquire
        from .storage import save
        data=acquire(args.season,args.input_dir,not args.offline_tables,args.lineups)
        print(f"Saved snapshot: {save(data)}; players: {len(data['players'])}")
        for w in data['meta']['warnings']:print('WARNING:',w)
    elif args.command=='snapshots':
        from .storage import list_snapshots
        for row in list_snapshots(args.season):print(*row)
    else:
        from .storage import engine,init
        with engine().begin() as conn:init(conn)
        print('PostgreSQL initialized.')

if __name__=='__main__':main()
