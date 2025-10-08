"""
ra_trigger.py

Trigger a node's TriggerEnter RPC:

Usage:
  python ra_trigger.py --target 0 --hold 2000

This will call the node listening on localhost:6000+target and ask it to attempt to enter CS.
"""
import argparse
import grpc
import ra_pb2
import ra_pb2_grpc

def main():
    p = argparse.ArgumentParser()
    p.add_argument('--target', type=int, required=True)
    p.add_argument('--hold', type=int, default=2000)
    args = p.parse_args()
    addr = f'localhost:{6000 + args.target}'
    with grpc.insecure_channel(addr) as ch:
        stub = ra_pb2_grpc.RAServiceStub(ch)
        resp = stub.TriggerEnter(ra_pb2.Trigger(hold_ms=args.hold), timeout=5)
        print('Trigger response:', resp.ok, resp.msg)

if __name__ == '__main__':
    main()
