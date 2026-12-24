package main

import (
	"fmt"

	"github.com/hypebeast/go-osc/osc"
)

func main() {
	var sum int64
	for i := int32(0); i < 1_000_000; i++ {
		packet := osc.NewMessage("/mix", i, float32(0.5), "gain")
		wire, err := packet.MarshalBinary()
		if err != nil {
			panic(err)
		}
		decoded, err := osc.ParsePacket(string(wire))
		if err != nil {
			panic(err)
		}
		msg := decoded.(*osc.Message)
		args := msg.Arguments
		if msg.Address != "/mix" || len(args) != 3 || args[1] != float32(0.5) || args[2] != "gain" {
			panic("invalid message")
		}
		sum += int64(args[0].(int32))
	}
	fmt.Println(sum)
}
